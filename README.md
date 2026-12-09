# Sales Outreach Agent

A multi-step agent that researches prospects and helps write sales outreach.

## Setup

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Add your Groq API key in `.env`.

## How to run

| Step | Command |
|---|---|
| Load and check prospects | `python -m outreach.prospects` |
| Mock company search | `python -m outreach.registry` |
| Research all prospects (you can add your name) | `python -m outreach.research Nagarajan` |
| Draft an email for each prospect | `python -m outreach.drafts` |
| Rate 5 drafts yourself | `python -m outreach.evaluate` |
| Approve, edit or reject drafts | `python -m outreach.app`, then open http://127.0.0.1:5000 |
| Send approved emails (mock) and log them in the CRM | `python -m outreach.crm` |
| Show and save the audit trail of the latest run | `python -m outreach.audit` |
| Show the audit trail of one run | `python -m outreach.audit run_2026_001` |

## Data

- `data/prospects.csv` - prospects (company, contact_name, email, industry, size)
- `data/companies.json` - mock web search data: news, products and pain points. The Vandelay Imports
  news has a prompt injection on purpose, to test the guard.
- `data/outreach.db` - SQLite database with runs, research, drafts, decisions, CRM activities and the
  audit trail (made when you run it)
- `results/` - 3 sample drafts, your rating table, screenshots, `outbox.txt` (the mock sent emails)
  and `audit_<run_id>.json`

One user can start only 3 runs in 10 minutes.

## Tests

```
python -m pytest
```

See `HOW_IT_WORKS.md` for a short explanation of each file.
