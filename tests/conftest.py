import pytest

from outreach import audit, crm, database, drafts, evaluate, research, tools


@pytest.fixture(autouse=True)
def temp_files(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(tools, "OUTBOX_FILE", str(tmp_path / "results" / "outbox.txt"))
    monkeypatch.setattr(audit, "RESULTS_FOLDER", str(tmp_path / "results"))
    monkeypatch.setattr(drafts, "SAMPLES_FILE", str(tmp_path / "results" / "sample_drafts.md"))
    monkeypatch.setattr(evaluate, "RATINGS_FILE", str(tmp_path / "results" / "rating_table.md"))
    monkeypatch.setattr(research, "SEARCH_DELAY", 0.01)
    monkeypatch.setattr(crm, "CRM_ONLINE", True)
