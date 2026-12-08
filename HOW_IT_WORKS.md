# How it works

**outreach/prospects.py** - `load_prospects()` reads `data/prospects.csv`. `check_row()` checks that
every field is filled, the email looks like an email and size is a number. Bad rows are skipped and
printed with their line number. If a column is missing, it stops with an error.

**outreach/tools.py** - `search_company(name)` is a mock web search. It reads `data/companies.json`
and returns the news, products and pain points of the company.

**outreach/registry.py** - `REGISTRY` stores each tool with its schema and risk level.
`search_company` is READ, so `execute_tool()` runs it at once. DELETE_SEND tools would need approval.

**tests/** - checks the CSV validation, the mock search and the registry. Run `python -m pytest`.
