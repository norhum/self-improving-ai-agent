import json
import urllib.error
import urllib.parse
import urllib.request

from ..settings import SERPAPI_API_KEY

NAME = "web_search"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Search the web for recent information and return top results with links.",
        "parameters": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-10, default 5).",
                },
            },
        },
    },
}

SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"


def web_search(query: str, max_results: int = 5) -> str:
    """Search the web via SerpApi and return formatted top results."""
    query = (query or "").strip()
    if not query:
        return "ERROR: empty query"

    try:
        count = int(max_results)
    except (TypeError, ValueError):
        return "ERROR: max_results must be an integer"

    if count < 1:
        count = 1
    if count > 10:
        count = 10

    if not SERPAPI_API_KEY:
        return "ERROR: SERPAPI_API_KEY is not set"

    params = urllib.parse.urlencode({
        "engine": "google",
        "q": query,
        "api_key": SERPAPI_API_KEY,
        "hl": "en",
        "gl": "us",
        "num": count,
    })
    url = f"{SERPAPI_SEARCH_URL}?{params}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return f"ERROR: web_search HTTP {e.code}"
    except urllib.error.URLError as e:
        return f"ERROR: web_search network error: {e.reason}"
    except TimeoutError:
        return "ERROR: web_search timeout"

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return "ERROR: web_search returned invalid JSON"

    if data.get("error"):
        return f"ERROR: {data['error']}"

    results = data.get("organic_results") or []
    if not results:
        return "No results found."

    lines = []
    for idx, item in enumerate(results[:count], start=1):
        title = (item.get("title") or "").strip() or "(no title)"
        link = (item.get("link") or "").strip() or "(no url)"
        snippet = " ".join((item.get("snippet") or "").split()).strip()
        if len(snippet) > 280:
            snippet = snippet[:280].rstrip() + "..."
        date = (item.get("date") or "").strip()
        if date:
            lines.append(f"{idx}. {title}\nURL: {link}\nDate: {date}\nSnippet: {snippet}")
        else:
            lines.append(f"{idx}. {title}\nURL: {link}\nSnippet: {snippet}")

    return "\n\n".join(lines)
