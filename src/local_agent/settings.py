import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_BOT_FILE = PROJECT_ROOT / ".env.bot"


def _strip_wrapping_quotes(value: str) -> str:
    if len(value) >= 2 and ((value[0] == value[-1] == '"') or (value[0] == value[-1] == "'")):
        return value[1:-1]
    return value


def _load_env_file(path: Path) -> None:
    """Load KEY=VALUE lines from an env file without overriding existing process env."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue

        value = value.strip()
        if value and value[0] not in {"'", '"'} and " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        value = _strip_wrapping_quotes(value)

        os.environ.setdefault(key, value)


_load_env_file(ENV_BOT_FILE)


PROVIDER = (os.getenv("AGENT_PROVIDER") or "openrouter").strip().lower()
OLLAMA_MODEL = (os.getenv("OLLAMA_MODEL") or "gpt-oss:20b").strip()
OPENROUTER_MODEL = (os.getenv("OPENROUTER_MODEL") or "openrouter/free").strip()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

MAX_TOOL_ROUNDS = 12

# Keep workspace fixed to the repository's dedicated workspace directory.
WORKSPACE = (PROJECT_ROOT / "workspace").resolve()
MEMORY_FILE = WORKSPACE / "memory.md"
SELF_EDIT_STATE_FILE = WORKSPACE / "self_edit_state.json"
SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY")
