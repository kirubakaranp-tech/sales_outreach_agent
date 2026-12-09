# Sales Outreach Agent

A multi-step agent that researches prospects and helps write sales outreach.

## Setup

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Add your Groq API key in `.env`. The cost in the run summary uses `INPUT_PRICE_PER_MILLION=0.15` and
`OUTPUT_PRICE_PER_MILLION=0.60` (USD). Check the price for your model at console.groq.com and change
them in `.env` if needed.

## Architecture

```mermaid
flowchart TD
    A[prospects.csv or upload on the page] --> B{{Rate limit + input guard}}
    B --> C[Research: mock web search, 3 at a time]
    C --> D{{Injection guard}}
    D -- attack --> BL[BLOCKED]
    D -- safe --> E[LLM writes the email: Groq + Pydantic]
    E --> F{{Output guard: claims + personal data}}
    F -- bad --> BL
    F -- ok --> G[DRAFT]
    G --> H[Human review on the web page]
    H -- reject with reason --> R[REJECTED]
    H -- approve or edit --> I[APPROVED]
    I --> J[Mock send + one CRM row]
    J --> K[SENT]
    C & E & H & J -.-> L[(SQLite + audit trail)]
    L --> M[Report: time, tokens, cost]
```

The same diagram as a picture: `docs/architecture.png`.

- `outreach/` - the agent code, one file for each step (see `HOW_IT_WORKS.md`)
- `outreach/templates/` - HTML of the approval page
- `data/outreach.db` - SQLite: runs, research, drafts, decisions, crm_activities, audit_trail, user_runs
- `tests/` - pytest tests, with a fake LLM so no API key is needed

## Run the complete workflow

```
python -m outreach.research kirubakaran
python -m outreach.drafts
python -m outreach.app
python -m outreach.crm
python -m outreach.audit
python -m outreach.report
```

1. Research all 10 prospects. A new run id is made, for example `run_2026_002`.
2. Draft an email for each prospect with the LLM. Vandelay Imports is blocked by the injection guard.
3. Open http://127.0.0.1:5000 and approve, edit or reject the drafts. Stop the page with Ctrl+C.
4. Send the approved emails (mock) and log them in the CRM.
5. Show the audit trail and save it in `results/audit_<run_id>.json`.
6. Show the run summary (time, tokens, cost, drafts, approvals) and save it in
   `results/run_summary_<run_id>.md`.

## All commands

| Step | Command |
|---|---|
| Load and check prospects | `python -m outreach.prospects` |
| Mock company search | `python -m outreach.registry` |
| Research all prospects (you can add your name) | `python -m outreach.research kirubakaran` |
| Draft an email for each prospect | `python -m outreach.drafts` |
| Rate 5 drafts yourself | `python -m outreach.evaluate` |
| Approve, edit or reject drafts | `python -m outreach.app`, then open http://127.0.0.1:5000 |
| Send approved emails (mock) and log them in the CRM | `python -m outreach.crm` |
| Show and save the audit trail of the latest run | `python -m outreach.audit` |
| Show the audit trail of one run | `python -m outreach.audit run_2026_001` |
| Run summary table of the latest run | `python -m outreach.report` |

## Data

- `data/prospects.csv` - prospects (company, contact_name, email, industry, size)
- `data/companies.json` - mock web search data: news, products and pain points. The Vandelay Imports
  news has a prompt injection on purpose, to test the guard.
- `data/outreach.db` - SQLite database with runs, research, drafts, decisions, CRM activities and the
  audit trail (made when you run it)
- `results/` - 3 sample drafts, your rating table, screenshots, `outbox.txt` (the mock sent emails)
  `audit_<run_id>.json`, `run_summary_<run_id>.md`, the test report and the coverage report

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
7. Every step is saved in the audit trail. One user can start only 3 runs in 10 minutes, and each run
   stops drafting when it has used 50000 tokens.

## Tests

```
python -m pytest
```

`tests/test_units.py` has the unit tests for CSV validation, risk levels and the state machine, and
`tests/test_safety.py` checks the safety rules. To save a test report:

```
python -m pytest -v | Out-File -Encoding utf8 results\test_report.txt
```

Coverage of the safety code (guardrail, approval, crm, registry, prospects, audit, tools). The
target is 80%, set in `pyproject.toml`:

```
python -m pytest --cov --cov-report=term-missing | Out-File -Encoding utf8 results\coverage_report.txt
```

See `HOW_IT_WORKS.md` for a short explanation of each file and `DEMO.md` for the 7-minute demo.
