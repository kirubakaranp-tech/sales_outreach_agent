# How it works

**outreach/prospects.py** - `load_prospects()` reads `data/prospects.csv`. `check_row()` checks that
every field is filled, the email looks like an email and size is a number. Bad rows are skipped and
printed with their line number. If a column is missing, it stops with an error.

**outreach/tools.py** - `search_company(name)` is a mock web search. It reads `data/companies.json`
and returns the news, products and pain points of the company. `send_email()` is a mock sender: it only
adds the email to `results/outbox.txt`.

**outreach/registry.py** - `REGISTRY` stores each tool with its schema and risk level.
`search_company` is READ, so `execute_tool()` runs it at once. `send_email` is DELETE_SEND, so it only
runs with `approved=True`.

**outreach/database.py** - SQLite tables in `data/outreach.db`: `runs`, `research`, `drafts`,
`decisions`, `crm_activities`, `audit_trail` and `user_runs`. `start_run()` makes the next run id like
`run_2026_001`.
`save_research()` and `save_draft()` save each prospect with its run id.

**outreach/audit.py** - `log_step()` saves every step in `audit_trail` with run_id, timestamp, step,
thought, action, action_input, observation and tokens. Emails and phone numbers are masked first.
`python -m outreach.audit` prints the steps of a run and saves them in `results/audit_<run_id>.json`.

**outreach/research.py** - `run_research()` first checks the rate limit: one user can start only 3
runs in 10 minutes (counted in `user_runs`). Then the input guard checks the CSV file, and it loads the
prospects and searches every company.
`asyncio.Semaphore(3)` lets only 3 searches run at the same time. A company with no search result
is saved as "no research" and the others continue.

**outreach/llm.py** - `ask_llm()` sends a prompt to Groq with the key from `.env` and returns the text and
the usage: tokens and cost (input and output tokens times the price per million).

**outreach/report.py** - reads the database and the audit trail of a run and makes the run summary table:
time, tokens, cost, drafts, approvals, sent emails and CRM rows.

**outreach/drafts.py** - the prompt has the research notes, contact name, industry and our fixed pitch.
Before the LLM is called, the research text is checked for a prompt injection (an instruction to the
AI hidden in the web text). If one is found, the email is BLOCKED and the LLM never sees the text.
The LLM must answer with JSON (subject, body, personalisation_points) and the Pydantic class
`EmailDraft` checks it. Good emails are saved with status DRAFT. If the answer is not valid or fails the
guardrail, the LLM gets one more try, then it is saved as BLOCKED. Prospects with no research are skipped.
Running it again keeps the emails that are already reviewed.

**outreach/guardrail.py** - all the guards.
- Input guard `check_csv_file()`: only a .csv file with the right columns and at least one valid row.
- Injection guard `find_injection()`: looks for phrases like "ignore all previous instructions".
- Output guard: `find_pii()` blocks phone numbers and any email address except the contact's business
  email, and `find_unsupported_claims()` checks that every number and name is in the notes or the pitch
  and that words like "guarantee" are not used.

These are simple checks and can miss things, so you also rate accuracy yourself.

**outreach/evaluate.py** - asks you to rate 5 drafts from 1 to 5 for relevance, tone and accuracy and
saves `results/rating_table.md`.

**outreach/approval.py** - the state machine. `NEXT_STATUS` says where an email can go: DRAFT to
APPROVED or REJECTED, and APPROVED to SENT. Any other move is refused, so an email is only SENT after
it is APPROVED. Every decision is saved in the `decisions` table (reviewer, time, reason) and in the
audit trail.

**outreach/app.py** - the Flask web page, with the HTML in `outreach/templates/`. The tabs show the DRAFT,
APPROVED, REJECTED and SENT emails. A DRAFT email has Approve, Edit and Approve, and Reject (needs a
reason). An APPROVED email has a Send button, which uses `send_and_log()` from `crm.py`. The API
`POST /api/drafts/<id>/send` does the same and answers 403 if the email is not APPROVED.

**outreach/crm.py** - `send_and_log()` sends an APPROVED email with the mock sender and saves one row in
`crm_activities` (the prospect_id is the email). The table has `UNIQUE (run_id, prospect_id)` and the insert
is `INSERT OR IGNORE`, so the same email is never logged twice. Every CRM row has the run_id, and the audit
trail gets a `send_email` step with the CRM row id. `python -m outreach.crm` sends all APPROVED emails and
prints the summary. Running it again sends nothing new. Each email gets a message id, and the mock sender
skips an id it already sent. `CRM_ONLINE = False` makes the mock CRM "down": then `CRMDownError` is
raised and the email stays APPROVED.

**tests/** - checks the CSV validation, the mock search, the registry, research, drafts, the rating,
the approval page, the CRM logging, the guards (`test_guards.py`), the safety rules (`test_safety.py`)
and small unit tests (`test_units.py`).
The tests use a fake LLM, so they need no API key. Run `python -m pytest`.
