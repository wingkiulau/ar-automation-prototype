"""
AR Follow-Up Automation — Streamlit prototype
Automates the daily accounts receivable follow-up workflow:
prioritization, email drafting, and anomaly flagging.
"""

import os
import json
import streamlit as st
import pandas as pd
from openai import OpenAI

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="AR Follow-Up Automation",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── OpenAI client ─────────────────────────────────────────────────────────────

def get_openai_client() -> OpenAI:
    """Return an OpenAI client using st.secrets or OPENAI_API_KEY env var."""
    try:
        api_key = st.secrets["OPENAI_API_KEY"]
    except (KeyError, FileNotFoundError):
        api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        st.error(
            "OpenAI API key not found. "
            "Add `OPENAI_API_KEY` to `.streamlit/secrets.toml` or set it as an environment variable."
        )
        st.stop()
    return OpenAI(api_key=api_key)


# ── Rule-based anomaly detection ──────────────────────────────────────────────

def flag_anomalies(df: pd.DataFrame) -> pd.DataFrame:
    """
    Flag accounts that need human review before any automated outreach.
    Triggers: amount > $50k, days_overdue > 120, or payment_history = 'disputed'.
    """
    flagged = []
    for _, row in df.iterrows():
        reasons = []
        if float(row["amount"]) > 50_000:
            reasons.append(f"High-value invoice (${float(row['amount']):,.0f})")
        if int(row["days_overdue"]) > 120:
            reasons.append(f"Severely overdue ({row['days_overdue']} days)")
        if str(row["payment_history"]).strip().lower() == "disputed":
            reasons.append("Payment disputed — billing/legal review required")
        if reasons:
            flagged.append({**row.to_dict(), "flag_reasons": " | ".join(reasons)})

    return (
        pd.DataFrame(flagged)
        if flagged
        else pd.DataFrame(columns=list(df.columns) + ["flag_reasons"])
    )


# ── AI: account prioritization ────────────────────────────────────────────────

def prioritize_accounts(client: OpenAI, df: pd.DataFrame) -> pd.DataFrame:
    """
    Send all accounts to GPT-4o Mini in a single call.
    Returns a DataFrame with invoice_id, priority_score (1–10), and reasoning.
    """
    accounts = df[
        ["invoice_id", "client_name", "amount", "days_overdue", "payment_history"]
    ].to_dict(orient="records")

    prompt = f"""You are an accounts receivable specialist. Analyze these overdue invoices and assign a priority score (1–10, where 10 = most urgent).

Prioritization factors (in descending weight):
1. Days overdue — >90 days is critical; >60 is elevated
2. Amount owed — larger balances deserve more urgency
3. Payment history — "chronic-late" is highest risk, "late-once" is moderate, "on-time" is lowest

Return a JSON object with a single key "accounts" containing an array. Each element must include:
- invoice_id  (string, unchanged from input)
- priority_score  (integer, 1–10)
- reasoning  (string, one sentence max explaining the score)

Invoices:
{json.dumps(accounts, default=str)}"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.2,
    )

    parsed = json.loads(response.choices[0].message.content)

    # Expect {"accounts": [...]}, but handle edge cases gracefully
    if "accounts" in parsed:
        rows = parsed["accounts"]
    else:
        rows = next((v for v in parsed.values() if isinstance(v, list)), [])

    return pd.DataFrame(rows)


# ── AI: per-account email drafting ────────────────────────────────────────────

def draft_email(client: OpenAI, row: pd.Series) -> str:
    """
    Generate a follow-up email whose tone scales with days overdue:
      1–30 days  → friendly reminder
      31–60 days → firm but professional
      61+ days   → escalation notice
    """
    days = int(row["days_overdue"])
    amount = float(row["amount"])

    if days <= 30:
        tone = (
            "a warm, friendly payment reminder — assume good faith, "
            "keep it brief and helpful"
        )
    elif days <= 60:
        tone = (
            "a firm but professional follow-up — convey urgency "
            "without being confrontational"
        )
    else:
        tone = (
            "a formal escalation notice — be direct about the seriousness "
            "and note that the account may be referred to collections or legal "
            "counsel if not resolved promptly"
        )

    prompt = f"""Draft {tone} for this overdue invoice.

Client: {row["client_name"]}
Invoice ID: {row["invoice_id"]}
Amount Due: ${amount:,.2f}
Days Overdue: {days}
Payment History: {row["payment_history"]}

Rules:
- Open with: Dear {row["client_name"]} Team,
- Reference the invoice ID and amount owed
- Keep it under 150 words
- Sign off as: AR Team | [Your Company Name]
- Do not include a subject line"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
        max_tokens=300,
    )

    return response.choices[0].message.content.strip()


# ── Display helpers ───────────────────────────────────────────────────────────

def priority_tier(score: int) -> str:
    if score >= 7:
        return "High"
    if score >= 4:
        return "Medium"
    return "Low"


def tier_icon(tier: str) -> str:
    return {"High": "🔴", "Medium": "🟡", "Low": "🟢"}.get(tier, "⚪")


# ── Sidebar ───────────────────────────────────────────────────────────────────

def render_sidebar():
    with st.sidebar:
        st.title("AR Follow-Up Automation")
        st.caption("Prototype — for demo purposes")
        st.markdown("---")
        st.markdown(
            """
**What this tool does:**
Reads an AR aging report, scores accounts by urgency, drafts outreach emails calibrated to severity, and flags high-risk accounts for human review.

---

**Manual steps it replaces:**
- Reviewing aging reports line by line
- Deciding which accounts to prioritize
- Writing individualized follow-up emails
- Identifying escalation or legal referral candidates

---

**Tone calibration:**

| Days Overdue | Email Tone |
|---|---|
| 1–30 | Friendly reminder |
| 31–60 | Firm & professional |
| 61+ | Escalation notice |

---

**Anomaly flags trigger when:**
- Amount > $50,000
- Days overdue > 120
- Payment history = `disputed`

---

**Required CSV columns:**
`invoice_id, client_name, amount, date_issued, due_date, days_overdue, payment_history, contact_email`
            """
        )


# ── Main app ──────────────────────────────────────────────────────────────────

def main():
    render_sidebar()

    st.title("Accounts Receivable Follow-Up Automation")
    st.caption(
        "AI-powered prioritization, email drafting, and anomaly flagging for overdue invoices"
    )
    st.divider()

    # ── 1. Load data ───────────────────────────────────────────────────────────
    st.subheader("Load AR Aging Report")

    col_upload, col_btn = st.columns([3, 1])
    with col_upload:
        uploaded_file = st.file_uploader(
            "Upload CSV", type=["csv"], label_visibility="collapsed"
        )
    with col_btn:
        load_sample = st.button("Use Sample Data", use_container_width=True)

    # Persist data-source choice across Streamlit reruns
    if load_sample:
        st.session_state["use_sample"] = True
    if uploaded_file is not None:
        st.session_state["use_sample"] = False

    df = None
    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
    elif st.session_state.get("use_sample"):
        df = pd.read_csv("sample_data.csv")

    if df is None:
        st.info(
            "Upload an AR aging CSV or click **Use Sample Data** "
            "to demo with 18 mock healthcare accounts."
        )
        return

    # Validate required columns
    required_cols = {
        "invoice_id", "client_name", "amount", "date_issued",
        "due_date", "days_overdue", "payment_history", "contact_email",
    }
    missing = required_cols - set(df.columns)
    if missing:
        st.error(f"Missing required columns: {', '.join(sorted(missing))}")
        return

    st.success(f"Loaded {len(df)} accounts.")

    with st.expander("Preview data", expanded=False):
        st.dataframe(df, use_container_width=True, hide_index=True)

    # Anomaly detection is rule-based — run it immediately, no API call needed
    flagged_df = flag_anomalies(df)

    st.divider()

    # ── 2. AI analysis ─────────────────────────────────────────────────────────
    st.subheader("AI Analysis")

    if st.button("Run AI Analysis", type="primary"):
        st.session_state.pop("results", None)  # Clear any stale results
        client = get_openai_client()

        with st.spinner("Step 1 / 2 — Prioritizing accounts…"):
            try:
                priority_df = prioritize_accounts(client, df)
                df = df.merge(
                    priority_df[["invoice_id", "priority_score", "reasoning"]],
                    on="invoice_id",
                    how="left",
                )
                df["priority_score"] = (
                    pd.to_numeric(df["priority_score"], errors="coerce")
                    .fillna(5)
                    .astype(int)
                )
                df["priority_tier"] = df["priority_score"].apply(priority_tier)
                df = df.sort_values("priority_score", ascending=False).reset_index(drop=True)
            except Exception as e:
                st.error(f"Prioritization failed: {e}")
                return

        with st.spinner("Step 2 / 2 — Drafting follow-up emails…"):
            try:
                bar = st.progress(0, text="Drafting emails…")
                emails = []
                for i, (_, row) in enumerate(df.iterrows()):
                    emails.append(draft_email(client, row))
                    bar.progress(
                        (i + 1) / len(df),
                        text=f"Drafting emails… {i + 1}/{len(df)}",
                    )
                df["email_draft"] = emails
                bar.empty()
            except Exception as e:
                st.error(f"Email drafting failed: {e}")
                return

        st.session_state["results"] = df
        st.session_state["flagged"] = flagged_df

    if "results" not in st.session_state:
        return

    render_dashboard(
        st.session_state["results"],
        st.session_state.get("flagged", flagged_df),
    )


# ── Dashboard ─────────────────────────────────────────────────────────────────

def render_dashboard(df: pd.DataFrame, flagged_df: pd.DataFrame):
    st.divider()

    # ── Summary metrics ────────────────────────────────────────────────────────
    total_ar = df["amount"].astype(float).sum()
    high_n = (df["priority_tier"] == "High").sum()
    med_n = (df["priority_tier"] == "Medium").sum()
    low_n = (df["priority_tier"] == "Low").sum()

    st.subheader("Summary")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Outstanding AR", f"${total_ar:,.0f}")
    c2.metric("🔴 High Priority", high_n)
    c3.metric("🟡 Medium Priority", med_n)
    c4.metric("🟢 Low Priority", low_n)
    c5.metric("⚠️ Flagged for Review", len(flagged_df))

    st.divider()

    # ── Flagged accounts ───────────────────────────────────────────────────────
    if not flagged_df.empty:
        st.subheader("⚠️ Flagged for Human Review")
        st.caption(
            "These accounts exceed automated-outreach thresholds. "
            "Review manually before sending any communication."
        )
        display = flagged_df[
            ["invoice_id", "client_name", "amount", "days_overdue", "payment_history", "flag_reasons"]
        ].copy()
        display["amount"] = display["amount"].apply(lambda x: f"${float(x):,.0f}")
        st.dataframe(
            display.rename(columns={
                "invoice_id": "Invoice ID",
                "client_name": "Client",
                "amount": "Amount",
                "days_overdue": "Days Overdue",
                "payment_history": "Payment History",
                "flag_reasons": "Reason Flagged",
            }),
            use_container_width=True,
            hide_index=True,
        )
        st.divider()

    # ── Prioritized account list ───────────────────────────────────────────────
    st.subheader("Prioritized Accounts")

    tier_filter = st.radio(
        "Filter",
        ["All", "🔴 High", "🟡 Medium", "🟢 Low"],
        horizontal=True,
        label_visibility="collapsed",
    )

    tier_map = {"🔴 High": "High", "🟡 Medium": "Medium", "🟢 Low": "Low"}
    view_df = (
        df if tier_filter == "All" else df[df["priority_tier"] == tier_map[tier_filter]]
    )

    for _, row in view_df.iterrows():
        tier = row["priority_tier"]
        icon = tier_icon(tier)
        score = int(row["priority_score"])

        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([3, 1.5, 1.5, 1.5])

            c1.markdown(
                f"**{row['client_name']}**  \n"
                f"<span style='color:gray;font-size:0.85em'>"
                f"{row['invoice_id']} &nbsp;·&nbsp; {row['contact_email']}"
                f"</span>",
                unsafe_allow_html=True,
            )
            c2.markdown(
                f"**${float(row['amount']):,.0f}**  \n"
                f"{row['days_overdue']} days overdue"
            )
            c3.markdown(
                f"**{row['payment_history']}**  \n"
                f"<span style='color:gray;font-size:0.85em'>payment history</span>",
                unsafe_allow_html=True,
            )
            c4.markdown(
                f"**Score: {score} / 10**  \n"
                f"{icon}&nbsp; **{tier}** priority",
                unsafe_allow_html=True,
            )

            if pd.notna(row.get("reasoning")):
                st.caption(f"AI: {row['reasoning']}")

            if pd.notna(row.get("email_draft")):
                with st.expander("View Draft Email"):
                    st.text_area(
                        "draft",
                        value=str(row["email_draft"]),
                        height=180,
                        key=f"email_{row['invoice_id']}",
                        label_visibility="collapsed",
                    )


if __name__ == "__main__":
    main()
