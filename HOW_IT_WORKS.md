# How it works

**outreach/prospects.py** - `load_prospects()` reads `data/prospects.csv`. `check_row()` checks that
every field is filled, the email looks like an email and size is a number. Bad rows are skipped and
printed with their line number. If a column is missing, it stops with an error.

**outreach/tools.py** - `search_company(name)` is a mock web search. It reads `data/companies.json`
and returns the news, products and pain points of the company.

**outreach/registry.py** - `REGISTRY` stores each tool with its schema and risk level.
`search_company` is READ, so `execute_tool()` runs it at once. DELETE_SEND tools would need approval.

**outreach/database.py** - SQLite tables in `data/outreach.db`: `runs`, `research` and `audit_log`.
`start_run()` makes the next run id like `run_2026_001`. `save_research()` saves the notes of one
prospect with its run id.

**outreach/audit.py** - `log_step()` saves every step in `audit_log`. Emails are masked first.
`get_audit()` reads all steps of one run.

**outreach/research.py** - `run_research()` loads the prospects and searches every company.
`asyncio.Semaphore(3)` lets only 3 searches run at the same time. A company with no search result
is saved as "no research" and the others continue.

**tests/** - checks the CSV validation, the mock search, the registry and the research step. Run `python -m pytest`.
