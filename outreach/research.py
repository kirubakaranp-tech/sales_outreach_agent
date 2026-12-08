import asyncio
import time

from outreach.audit import log_step
from outreach.database import finish_run, save_research, start_run
from outreach.prospects import load_prospects
from outreach.registry import execute_tool

CONCURRENCY = 3
SEARCH_DELAY = 1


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

    log_step(run_id, "search_company", {"company": prospect["company"], "ok": result["ok"]})
    if result["ok"] and "news" in result["result"]:
        status = "researched"
        notes = make_notes(result["result"])
    else:
        status = "no research"
        notes = ""
    save_research(run_id, prospect, status, notes)
    log_step(run_id, "save_research", {"company": prospect["company"], "contact": prospect["email"],
                                       "status": status})
    return {"company": prospect["company"], "status": status}


async def research_all(prospects, run_id):
    semaphore = asyncio.Semaphore(CONCURRENCY)
    counter = {"running": 0, "max_running": 0}
    jobs = []
    for prospect in prospects:
        jobs.append(research_prospect(prospect, run_id, semaphore, counter))
    results = await asyncio.gather(*jobs)
    return results, counter["max_running"]


def run_research():
    run_id = start_run()
    log_step(run_id, "run_started", {})
    prospects, invalid = load_prospects()
    log_step(run_id, "prospects_loaded", {"valid": len(prospects), "invalid": len(invalid)})

    start = time.time()
    results, max_running = asyncio.run(research_all(prospects, run_id))
    seconds = time.time() - start

    researched = 0
    for result in results:
        if result["status"] == "researched":
            researched = researched + 1
    no_result = len(results) - researched
    finish_run(run_id, researched, no_result)
    log_step(run_id, "run_finished", {"researched": researched, "no_result": no_result})

    for result in results:
        print(f"  {result['company']:<18} {result['status']}")
    print(f"Searches: {len(results)} in {seconds:.1f} s, at most {max_running} at the same time")
    print(f"Researched {researched}/{len(results)} prospects ({no_result} no result)")
    print(f"Run id: {run_id}")
    return {"run_id": run_id, "results": results, "researched": researched, "no_result": no_result,
            "max_running": max_running, "seconds": seconds}


if __name__ == "__main__":
    run_research()
