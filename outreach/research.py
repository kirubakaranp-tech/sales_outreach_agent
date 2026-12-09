import asyncio
import getpass
import sys
import time

from outreach.audit import log_step
from outreach.database import count_recent_runs, finish_run, save_research, save_user_run, start_run
from outreach.guardrail import check_csv_file
from outreach.prospects import PROSPECTS_FILE, load_prospects
from outreach.registry import execute_tool

CONCURRENCY = 3
SEARCH_DELAY = 1
MAX_RUNS_PER_USER = 3
RATE_LIMIT_MINUTES = 10


def make_notes(result):
    return (f"News: {result['news']} Products: {', '.join(result['products'])}. "
            f"Pain points: {', '.join(result['pain_points'])}.")


async def research_prospect(prospect, run_id, semaphore, counter):
    async with semaphore:
        counter["running"] = counter["running"] + 1
        if counter["running"] > counter["max_running"]:
            counter["max_running"] = counter["running"]
        await asyncio.sleep(SEARCH_DELAY)
        result = execute_tool("search_company", {"name": prospect["company"]})
        counter["running"] = counter["running"] - 1

    if result["ok"] and "news" in result["result"]:
        status = "researched"
        notes = make_notes(result["result"])
    else:
        status = "no research"
        notes = ""
    save_research(run_id, prospect, status, notes)
    log_step(run_id, "research", f"Find news, products and pain points for {prospect['company']}.",
             "search_company", {"name": prospect["company"]}, {"status": status, "notes": notes})
    return {"company": prospect["company"], "status": status}


async def research_all(prospects, run_id):
    semaphore = asyncio.Semaphore(CONCURRENCY)
    counter = {"running": 0, "max_running": 0}
    jobs = []
    for prospect in prospects:
        jobs.append(research_prospect(prospect, run_id, semaphore, counter))
    results = await asyncio.gather(*jobs)
    return results, counter["max_running"]


def run_research(user=None):
    if user is None:
        user = getpass.getuser()
    limit_thought = f"One user may start only {MAX_RUNS_PER_USER} runs in {RATE_LIMIT_MINUTES} minutes."
    recent_runs = count_recent_runs(user, RATE_LIMIT_MINUTES)
    if recent_runs >= MAX_RUNS_PER_USER:
        log_step("rate_limited", "rate_limit", limit_thought, "check_rate_limit", {"user": user},
                 {"allowed": False, "recent_runs": recent_runs})
        print(f"Rate limit: {user} already started {recent_runs} runs in the last {RATE_LIMIT_MINUTES} minutes. "
              "Please wait and try again.")
        return None

    run_id = start_run()
    save_user_run(user, run_id)
    log_step(run_id, "rate_limit", limit_thought, "check_rate_limit", {"user": user},
             {"allowed": True, "recent_runs": recent_runs})
    log_step(run_id, "start", "Start a new outreach run.", "start_run", {"user": user}, {"run_id": run_id})

    csv_thought = "Only a valid prospects CSV file may be used."
    problem = check_csv_file(PROSPECTS_FILE)
    if problem is not None:
        log_step(run_id, "input_guard", csv_thought, "check_csv_file", {"file": PROSPECTS_FILE},
                 {"blocked": True, "reason": problem})
        finish_run(run_id, 0, 0)
        print(f"Stopped by the input guard: {problem}")
        return None

    prospects, invalid = load_prospects(PROSPECTS_FILE)
    skipped = []
    for row in invalid:
        skipped.append({"row": row["row"], "problem": row["problem"]})
    log_step(run_id, "input_guard", csv_thought, "check_csv_file", {"file": PROSPECTS_FILE},
             {"blocked": False, "valid_rows": len(prospects), "skipped_rows": skipped})

    start = time.time()
    results, max_running = asyncio.run(research_all(prospects, run_id))
    seconds = time.time() - start

    researched = 0
    for result in results:
        if result["status"] == "researched":
            researched = researched + 1
    no_result = len(results) - researched
    finish_run(run_id, researched, no_result)
    log_step(run_id, "finish", "Count the research results.", "finish_run", {"run_id": run_id},
             {"researched": researched, "no_result": no_result})

    for result in results:
        print(f"  {result['company']:<18} {result['status']}")
    print(f"Searches: {len(results)} in {seconds:.1f} s, at most {max_running} at the same time")
    print(f"Researched {researched}/{len(results)} prospects ({no_result} no result)")
    print(f"Run id: {run_id}")
    print(f"Started by: {user}")
    return {"run_id": run_id, "results": results, "researched": researched, "no_result": no_result,
            "max_running": max_running, "seconds": seconds}


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_research(sys.argv[1])
    else:
        run_research()
