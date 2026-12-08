# Sales Outreach Agent

A multi-step agent that researches prospects and helps write sales outreach.

## Setup

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## How to run

| Step | Command |
|---|---|
| Load and check prospects | `python -m outreach.prospects` |
| Mock company search | `python -m outreach.registry` |

## Data

- `data/prospects.csv` - prospects (company, contact_name, email, industry, size)
- `data/companies.json` - mock web search data: news, products and pain points

## Tests

```
python -m pytest
```

See `HOW_IT_WORKS.md` for a short explanation of each file.
