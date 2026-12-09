# Demo (7 minutes)

## Before the demo

- `.env` has the Groq key, and `python -m pytest` shows all tests passed.
- Do not start more than 3 research runs in the 10 minutes before the demo (rate limit).
- Open two PowerShell windows in the project folder and one browser tab.
- Window 1: `python -m outreach.app`, then open http://127.0.0.1:5000

## Script

| Time | Do | Say |
|---|---|---|
| 0:00 - 0:45 | Show the architecture in `README.md` | "The agent researches 10 prospects, writes emails with an LLM, and a human approves every email before it is sent. Every step goes into an audit trail." |
| 0:45 - 1:30 | On the page, upload `data/demo_bad.csv`, then upload `data/prospects.csv` | "The input guard only accepts a valid CSV. The bad file is blocked. The good file has 10 prospects and 1 bad row is skipped." |
| 1:30 - 2:30 | Window 2: `python -m outreach.research kirubakaran` | "Only 3 searches run at the same time. Pied Piper has no search result, the run continues." |
| 2:30 - 3:30 | Window 2: `python -m outreach.drafts` | "Each email is checked by Pydantic and the output guard. Vandelay Imports is BLOCKED: its web text has a prompt injection, so the LLM never sees it. Here are the tokens and the cost." |
| 3:30 - 5:00 | Refresh the page. Approve 2 emails, Edit and Approve 1, Reject 1 with a reason. Open the BLOCKED tab | "Nothing is sent without a human. A reject needs a reason. Every decision is saved with reviewer, time and reason." |
| 5:00 - 5:45 | Window 2: `python -m outreach.crm`, then the SENT tab | "Only APPROVED emails are sent (mock) and logged in the CRM. The rejected one has no CRM row. If I run it again, nothing is sent twice." Run it again to show "Nothing new to send". |
| 5:45 - 6:30 | Window 2: `python -m outreach.audit`, then `python -m outreach.report` | "This is the full audit trail of the run: thought, action, input, observation and tokens. Here is the injection_guard event. The report shows time, tokens, cost, drafts and approvals." |
| 6:30 - 7:00 | Window 2: `python -m pytest tests/test_safety.py -v` | "These tests prove the rules: no send without approval (the API answers 403), no duplicates after a restart, and nothing is marked as logged when the CRM is down." |

## Questions

**What if the agent sends the wrong email?**

- The agent can not send on its own. Only an email that a human APPROVED can move to SENT. Any other
  call is refused, also when someone calls the API directly (403).
- Before a human sees the email, the guards block made-up claims, personal data and prompt injections.
- The sender in this project is a mock. A real sender would plug in at the same place, behind the
  same approval check.
- If a wrong email still goes out, the audit trail shows who approved it, when and why, and the CRM row
  is linked by run_id. So we can find it quickly, contact the prospect, and add a new guard rule and a
  test so it does not happen again.

**How do you stop runaway costs?**

- One user can start only 3 runs in 10 minutes (rate limit).
- Each run has a token budget (`TOKEN_BUDGET = 50000` in `drafts.py`). When it is used up, drafting
  stops and the stop is written to the audit trail.
- The LLM gets at most 2 tries for each email.
- The injection guard runs before the LLM, so blocked text costs no tokens.
- Every LLM step saves its tokens and cost, and `python -m outreach.report` shows the total for each run.

## After the demo: merge the Pull Request

On GitHub (https://github.com/kirubakaranp-tech/sales_outreach_agent):

1. Pull requests -> New pull request.
2. base: `main`, compare: `feature/outreach-agent` -> Create pull request.
3. Merge pull request -> Confirm merge.

Then on your PC:

```
git checkout main
git pull
```
