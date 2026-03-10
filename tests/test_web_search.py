from local_agent.tools import web_search


def test_web_search_rejects_empty_query():
    result = web_search.web_search("")
    assert result == "ERROR: empty query"


def test_web_search_validates_max_results_before_network(monkeypatch):
    monkeypatch.setattr(web_search, "SERPAPI_API_KEY", "dummy")

    result = web_search.web_search("python", max_results="abc")
    assert result == "ERROR: max_results must be an integer"


def test_web_search_requires_api_key(monkeypatch):
    monkeypatch.setattr(web_search, "SERPAPI_API_KEY", None)

    result = web_search.web_search("latest python")
    assert result == "ERROR: SERPAPI_API_KEY is not set"
