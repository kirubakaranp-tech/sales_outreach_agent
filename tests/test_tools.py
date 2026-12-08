from outreach import registry
from outreach.prospects import load_prospects
from outreach.registry import REGISTRY, execute_tool, get_tool_schemas
from outreach.tools import search_company


def test_search_company_returns_news_products_and_pain_points():
    result = search_company("Acme")
    assert list(result) == ["news", "products", "pain_points"]
    assert "Chennai" in result["news"]


def test_search_company_ignores_case_and_spaces():
    assert search_company("  globex ")["products"] == ["Delivery tracking software for retail shops"]


def test_unknown_company():
    assert search_company("Nobody Ltd")["found"] is False
    assert search_company("Pied Piper")["found"] is False


def test_every_csv_company_except_pied_piper_has_mock_data():
    valid, invalid = load_prospects()
    missing = []
    for prospect in valid:
        if "news" not in search_company(prospect["company"]):
            missing.append(prospect["company"])
    assert missing == ["Pied Piper"]


def test_search_company_is_registered_as_read():
    assert REGISTRY["search_company"]["risk"] == "READ"
    assert get_tool_schemas()[0]["function"]["name"] == "search_company"


def test_execute_tool_runs_the_read_tool():
    result = execute_tool("search_company", {"name": "Globex"})
    assert result["ok"] is True
    assert result["risk"] == "READ"
    assert execute_tool("search_company", {}) == {"ok": False, "error": "missing argument: name"}
    assert execute_tool("delete_all", {}) == {"ok": False, "error": "unknown tool"}


def test_demo_output(capsys):
    registry.main()
    assert "search_company('Acme') -> {'news':" in capsys.readouterr().out
