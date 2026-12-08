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
| Research all prospects | `python -m outreach.research` |
| Show the audit trail of a run | `python -m outreach.audit run_2026_001` |
| Draft an email for each prospect | `python -m outreach.drafts` |
| Rate 5 drafts yourself | `python -m outreach.evaluate` |

## Data

- `data/prospects.csv` - prospects (company, contact_name, email, industry, size)
- `data/companies.json` - mock web search data: news, products and pain points
- `data/outreach.db` - SQLite database with runs, research, drafts and the audit trail (made when you run it)
- `results/` - 3 sample drafts and your rating table

## Tests

```
python -m pytest
```

See `HOW_IT_WORKS.md` for a short explanation of each file.
