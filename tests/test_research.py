import asyncio
from datetime import datetime

import pytest

from outreach import database, research
from outreach.audit import get_audit, log_step
from outreach.database import get_research, start_run
from outreach.prospects import load_prospects
from outreach.research import research_all, run_research

YEAR = datetime.now().year


@pytest.fixture(autouse=True)
def fresh_database(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(research, "SEARCH_DELAY", 0.05)


def test_run_ids_count_up():
    assert start_run() == f"run_{YEAR}_001"
    assert start_run() == f"run_{YEAR}_002"


def test_9_of_10_prospects_are_researched():
    result = run_research()
    assert result["researched"] == 9
    assert result["no_result"] == 1


def test_a_company_without_search_result_is_marked_and_the_rest_continue():
    result = run_research()
    statuses = {}
    for item in result["results"]:
        statuses[item["company"]] = item["status"]
    assert statuses["Pied Piper"] == "no research"
    assert statuses["Soylent Farms"] == "researched"


def test_research_is_saved_with_the_run_id():
    result = run_research()
    rows = get_research(result["run_id"])
    assert len(rows) == 10
    acme = rows[0]
    assert acme["run_id"] == result["run_id"]
    assert acme["company"] == "Acme"
    assert "Chennai" in acme["notes"]
    assert get_research("run_other") == []


def test_at_most_3_searches_run_at_the_same_time():
    prospects, invalid = load_prospects()
    run_id = start_run()
    results, max_running = asyncio.run(research_all(prospects, run_id))
    assert max_running == 3
    assert len(results) == 10


def test_the_limit_makes_it_faster_than_one_by_one(monkeypatch):
    monkeypatch.setattr(research, "SEARCH_DELAY", 0.1)
    monkeypatch.setattr(research, "CONCURRENCY", 1)
    one_by_one = run_research()["seconds"]
    monkeypatch.setattr(research, "CONCURRENCY", 3)
    three_at_a_time = run_research()["seconds"]
    assert three_at_a_time < one_by_one


def test_every_step_is_in_the_audit_trail():
    result = run_research()
    steps = get_audit(result["run_id"])
    names = []
    for step in steps:
        names.append(step["step"])
    assert names[:3] == ["rate_limit", "start", "input_guard"]
    assert names[-1] == "finish"
    assert names.count("research") == 10
    assert steps[-1]["observation"] == {"researched": 9, "no_result": 1}


def test_emails_and_phones_are_masked_in_the_audit_trail():
    log_step("run_x", "research", "a test", "save_research", {"contact": "ravi.menon@acme.example"},
             {"phone": "+91 98765 43210"})
    step = get_audit("run_x")[0]
    assert step["action_input"] == {"contact": "***@acme.example"}
    assert step["observation"] == {"phone": "***phone***"}


def test_main_prints_the_expected_lines(capsys):
    run_research()
    output = capsys.readouterr().out
    assert "Researched 9/10 prospects (1 no result)" in output
    assert f"Run id: run_{YEAR}_001" in output
    assert "at most 3 at the same time" in output
