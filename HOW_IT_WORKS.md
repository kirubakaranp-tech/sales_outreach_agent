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
`decisions`, `crm_activities` and `audit_log`. `start_run()` makes the next run id like `run_2026_001`.
`save_research()` and `save_draft()` save each prospect with its run id.

**outreach/audit.py** - `log_step()` saves every step in `audit_log`. Emails are masked first.
`get_audit()` reads all steps of one run.

**outreach/research.py** - `run_research()` loads the prospects and searches every company.
`asyncio.Semaphore(3)` lets only 3 searches run at the same time. A company with no search result
is saved as "no research" and the others continue.

**outreach/llm.py** - `ask_llm()` sends a prompt to Groq with the key from `.env`.

**outreach/drafts.py** - the prompt has the research notes, contact name, industry and our fixed pitch.
The LLM must answer with JSON (subject, body, personalisation_points) and the Pydantic class
`EmailDraft` checks it. Good emails are saved with status DRAFT. If the answer is not valid or fails the
guardrail, the LLM gets one more try, then it is saved as BLOCKED. Prospects with no research are skipped.
Running it again keeps the emails that are already reviewed.

**outreach/guardrail.py** - every number and name in the email must be in the notes or the pitch, and
words like "guarantee" are not allowed. It is a simple check and can miss a made-up claim with no number
or name, so you also rate accuracy yourself.

**outreach/evaluate.py** - asks you to rate 5 drafts from 1 to 5 for relevance, tone and accuracy and
saves `results/rating_table.md`.

**outreach/approval.py** - the state machine. `NEXT_STATUS` says where an email can go: DRAFT to
APPROVED or REJECTED, and APPROVED to SENT. Any other move is refused, so an email is only SENT after
it is APPROVED. Every decision is saved in the `decisions` table (reviewer, time, reason) and in the
audit trail.

**outreach/app.py** - the Flask web page, with the HTML in `outreach/templates/`. The tabs show the DRAFT,
APPROVED, REJECTED and SENT emails. A DRAFT email has Approve, Edit and Approve, and Reject (needs a
reason). An APPROVED email has a Send button, which uses `send_and_log()` from `crm.py`.

**outreach/crm.py** - `send_and_log()` sends an APPROVED email with the mock sender and saves one row in
`crm_activities` (the prospect_id is the email). The table has `UNIQUE (run_id, prospect_id)` and the insert
is `INSERT OR IGNORE`, so the same email is never logged twice. Every CRM row has the run_id, and the audit
trail gets a `crm_logged` step with the CRM row id. `python -m outreach.crm` sends all APPROVED emails and
prints the summary. Running it again sends nothing new.

**tests/** - checks the CSV validation, the mock search, the registry, research, drafts, the rating,
the approval page and the CRM logging. The tests use a fake LLM, so they need no API key.
Run `python -m pytest`.
