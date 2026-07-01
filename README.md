# AR Follow-Up Automation — Prototype

## What This Replaces

In healthcare billing, AR teams start every day with an aging report — a spreadsheet of every unpaid invoice sorted by how long it's been outstanding. Someone on the team goes through it manually:

1. Scans each row and decides which accounts to call or email first
2. Writes (or copy-pastes from a template) individual follow-up emails, adjusting tone by hand based on how late the invoice is
3. Flags anything unusual — large balances, disputed invoices, 90+ day accounts — and escalates to a manager or hands off to collections

This takes a billing coordinator 1–3 hours per day. It's repetitive, judgment-based work that follows consistent enough rules that AI can handle the bulk of it.

## How the Prototype Works

Upload an AR aging CSV → click **Run AI Analysis** → get back:

**Priority scores (1–10)** for every account, with a one-line rationale from GPT-4o Mini. The model weighs days overdue most heavily, then balance size, then payment history pattern (chronic-late > late-once > on-time).

**Draft follow-up emails** calibrated by severity:
- 1–30 days overdue → warm, friendly reminder
- 31–60 days overdue → firm, professional follow-up
- 61+ days overdue → formal escalation notice

**Anomaly flags** for accounts that shouldn't receive automated outreach:
- Amount > $50,000
- Days overdue > 120
- Payment history = `disputed`

**Summary dashboard** showing total outstanding AR, account counts by priority tier, and flagged items — all visible at a glance before anyone opens a single email.

## Tools Used

| Layer | Tool |
|---|---|
| UI | Streamlit |
| Data | Pandas |
| AI | OpenAI GPT-4o Mini |
| Language | Python 3.11+ |

GPT-4o Mini is used for two separate tasks: a batch prioritization call (all accounts in one request) and individual email drafts (one call per account). Total API cost for 18 accounts is roughly $0.01–0.03.

## Setup

```bash
pip install -r requirements.txt
```

Add your OpenAI key — either as a secrets file:
```toml
# .streamlit/secrets.toml
OPENAI_API_KEY = "sk-..."
```

Or as an environment variable:
```bash
export OPENAI_API_KEY="sk-..."
```

Then run:
```bash
streamlit run app.py
```

Click **Use Sample Data** to demo without uploading anything. The sample CSV contains 18 mock healthcare accounts with a realistic mix of overdue ranges, payment histories, and amounts.

## What I'd Build Next

**CRM integration.** Push prioritized accounts and draft emails directly into Salesforce or HubSpot. The billing team should work from one place, not bounce between tools.

**In-app approval + send.** Let coordinators review and edit email drafts, then send with one click via SendGrid or similar. Right now drafts live in the app; they need to reach inboxes.

**Outcome tracking.** Record which accounts paid after which email tone, how long after contact, whether priority score correlated with outcome. After a few months of data, the prioritization prompt can be tuned on real results instead of general heuristics.

**Auto-send tier.** Accounts below the anomaly threshold with straightforward payment history (late-once, small balance, short overdue) probably don't need a human in the loop at all. Set a confidence threshold and send approved templates automatically.

**Escalation routing.** Instead of just surfacing flagged accounts in a table, automatically open a ticket in Zendesk or Jira with the account details pre-filled, assigned to the right person by account size or region.
