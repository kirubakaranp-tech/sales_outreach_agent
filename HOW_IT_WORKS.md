# How it works

One short note for each file in `outreach/`.

- **prospects.py** - reads `data/prospects.csv`. `check_row()` skips bad rows (empty field, bad email,
  size not a number).
- **tools.py** - `search_company()` is a mock web search (it reads `data/companies.json`). `send_email()`
  is a mock sender: it adds the email to `results/outbox.txt` and never sends the same message id twice.
- **registry.py** - every tool has a risk level. READ tools run at once, DELETE_SEND tools (`send_email`)
  only run with `approved=True`.
- **database.py** - SQLite in `data/outreach.db`. `execute()` and `fetch()` run the SQL, the other
  functions save and read runs, research, drafts, decisions and CRM rows.
- **audit.py** - `log_step()` saves every step with run_id, timestamp, step, thought, action,
  action_input, observation and tokens. Emails and phone numbers are masked.
  `python -m outreach.audit` prints a run and saves `results/audit_<run_id>.json`.
- **guardrail.py** - the guards: `check_csv_file()` (input), `find_injection()` (prompt injection),
  `find_pii()` and `find_unsupported_claims()` (output: personal data and claims that are not in the
  notes). These are simple checks, so you also rate accuracy yourself.
- **research.py** - checks the rate limit (3 runs per user in 10 minutes) and the CSV, then searches all
  companies, 3 at a time (`asyncio.Semaphore`).
- **llm.py** - `ask_llm()` calls Groq and returns the text, the tokens and the cost.
- **drafts.py** - research text with a prompt injection is BLOCKED before the LLM sees it. The LLM answers
  with JSON, checked by Pydantic and the output guard (2 tries). Good emails are DRAFT, the rest BLOCKED.
  Drafting stops at the token budget. Running it again keeps the emails that are already reviewed.
- **evaluate.py** - you rate 5 drafts (relevance, tone, accuracy), saved in `results/rating_table.md`.
- **approval.py** - the state machine: DRAFT to APPROVED or REJECTED, APPROVED to SENT. Any other move is
  refused. Every decision is saved with reviewer, time and reason.
- **crm.py** - `send_and_log()` sends an APPROVED email (mock) and saves one CRM row
  (`UNIQUE (run_id, prospect_id)` + `INSERT OR IGNORE`). If the CRM is down (`CRM_ONLINE = False`), the
  email stays APPROVED. `python -m outreach.crm` sends all APPROVED emails and prints the summary.
- **report.py** - the run summary: time, tokens, cost, drafts, approvals and CRM rows.
- **app.py** and **templates/** - the Flask page: tabs, CSV upload, Approve / Edit and Approve / Reject
  and Send. The API `POST /api/drafts/<id>/send` answers 403 when the email is not APPROVED.

Tests in `tests/`: `test_units.py` (CSV, risk levels, state machine), `test_agent.py` (research, drafts,
guards, rating), `test_safety.py` (sending, CRM, restart, rate limit, report) and `test_app.py` (the web
page). They use a fake LLM, so no API key is needed.
