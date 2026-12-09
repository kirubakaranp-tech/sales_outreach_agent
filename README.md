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

## Safety rules

1. An email can only be sent when its status is APPROVED. Any other status is refused. The API
   `POST /api/drafts/<id>/send` answers 403.
2. The send tool has risk DELETE_SEND, so `execute_tool()` only runs it with approval.
3. Every email has a message id (`run_id-draft_id`). The mock sender never sends the same id twice,
   so if the agent stops in the middle of a run and starts again, no email is sent twice.
4. There is only one CRM row for each run and prospect (`UNIQUE` + `INSERT OR IGNORE`).
5. If the CRM is down, the email stays APPROVED and is not marked as logged (the API answers 503).
   Run `python -m outreach.crm` again when the CRM is back.
6. Research text is checked for prompt injection before the AI sees it. Emails are checked for
   personal data and claims that are not in the research.
7. Every step is saved in the audit trail. One user can start only 3 runs in 10 minutes.

## Tests

```
python -m pytest
```

`tests/test_safety.py` checks the safety rules. To save a test report:

```
python -m pytest -v | Out-File -Encoding utf8 results\test_report.txt
```

See `HOW_IT_WORKS.md` for a short explanation of each file.
