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


async def research_prospect(prospect, run_id, semaphore, counter):
    async with semaphore:
        counter["running"] += 1
        counter["max"] = max(counter["max"], counter["running"])
        await asyncio.sleep(SEARCH_DELAY)
        result = execute_tool("search_company", {"name": prospect["company"]})
        counter["running"] -= 1

    status, notes = "no research", ""
    if result["ok"] and "news" in result["result"]:
        data = result["result"]
        status = "researched"
        notes = (f"News: {data['news']} Products: {', '.join(data['products'])}. "
                 f"Pain points: {', '.join(data['pain_points'])}.")
    save_research(run_id, prospect, status, notes)
    log_step(run_id, "research", f"Find news, products and pain points for {prospect['company']}.",
             "search_company", {"name": prospect["company"]}, {"status": status, "notes": notes})
    return {"company": prospect["company"], "status": status}


async def research_all(prospects, run_id):
    semaphore = asyncio.Semaphore(CONCURRENCY)
    counter = {"running": 0, "max": 0}
    jobs = [research_prospect(prospect, run_id, semaphore, counter) for prospect in prospects]
    results = await asyncio.gather(*jobs)
    return results, counter["max"]


def run_research(user=None):
    user = user or getpass.getuser()
    thought = f"One user may start only {MAX_RUNS_PER_USER} runs in {RATE_LIMIT_MINUTES} minutes."
    recent_runs = count_recent_runs(user, RATE_LIMIT_MINUTES)
    if recent_runs >= MAX_RUNS_PER_USER:
        log_step("rate_limited", "rate_limit", thought, "check_rate_limit", {"user": user},
                 {"allowed": False, "recent_runs": recent_runs})
        print(f"Rate limit: {user} already started {recent_runs} runs in the last {RATE_LIMIT_MINUTES} minutes. "
              "Please wait and try again.")
        return None

    run_id = start_run()
    save_user_run(user, run_id)
    log_step(run_id, "rate_limit", thought, "check_rate_limit", {"user": user},
             {"allowed": True, "recent_runs": recent_runs})
    log_step(run_id, "start", "Start a new outreach run.", "start_run", {"user": user}, {"run_id": run_id})
    problem = check_csv_file(PROSPECTS_FILE)
    log_step(run_id, "input_guard", "Only a valid prospects CSV file may be used.", "check_csv_file",
             {"file": PROSPECTS_FILE}, {"blocked": problem is not None, "reason": problem})
    if problem is not None:
        finish_run(run_id, 0, 0)
        print(f"Stopped by the input guard: {problem}")
        return None

    prospects, invalid = load_prospects(PROSPECTS_FILE)
    start = time.time()
    results, max_running = asyncio.run(research_all(prospects, run_id))
    seconds = time.time() - start
    researched = len([result for result in results if result["status"] == "researched"])
    no_result = len(results) - researched
    finish_run(run_id, researched, no_result)
    log_step(run_id, "finish", "Count the research results.", "finish_run", {"run_id": run_id},
             {"researched": researched, "no_result": no_result, "skipped_rows": len(invalid)})

    for result in results:
        print(f"  {result['company']:<18} {result['status']}")
    print(f"Searches: {len(results)} in {seconds:.1f} s, at most {max_running} at the same time")
    print(f"Researched {researched}/{len(results)} prospects ({no_result} no result)")
    print(f"Run id: {run_id}")
    print(f"Started by: {user}")
    return {"run_id": run_id, "results": results, "researched": researched, "max_running": max_running,
            "seconds": seconds}


if __name__ == "__main__":
    run_research(sys.argv[1] if len(sys.argv) > 1 else None)
