# Local Agent

AI agent with CLI and Discord interfaces, focused on workspace-bounded file manipulation and web search.

For agents and automation: start with `AGENTS.md`.

## What It Does

- Runs a chat loop with tool calling.
- Safely operates on files inside the configured workspace.
- Uses web search for time-sensitive or external information.
- Uses `memory.md` in the workspace as durable memory through the `filesystem` tool.

## Available Tools

- `filesystem`: one action-based tool for workspace file/folder operations (`list`, `read`, `write`, `edit`, `delete`, `mkdir`, `move`).
- `plugin_manager`: inspect built-in tools and templates, then scaffold or edit server-local plugins under `src/local_agent/tools/plugins/`.
- `web_search`: query the web through SerpApi.

## Design Note

I also tried a different design where the model had effectively one tool: a Python interpreter. The idea was to expose the rest of the tool surface as normal Python functions, let the model write a Python file that imported those functions, and then run that file. In theory that would make self-revision easier because the agent could rewrite more of its own execution path. In practice it was not ideal: it made control, safety boundaries, and debugging worse than the current explicit tool-calling setup.

It is also important to give the agent a concrete target when asking it to improve itself. Specific failures, expected outputs, test cases, and constraints work much better than vague directions like "make it better." Without a concrete answer to aim at, the agent can spend effort on small irrelevant details or bloat the repo with changes that do not actually solve the real problem.

## Quick Start (Windows PowerShell, CLI)

1. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install the project (editable):

```powershell
python -m pip install --upgrade pip
pip install -e .[dev]
```

3. Choose one provider setup.

OpenRouter (remote API):

```powershell
$env:AGENT_PROVIDER = "openrouter"
$env:OPENROUTER_API_KEY = "your_openrouter_api_key"
$env:OPENROUTER_MODEL = "openrouter/free"   # optional override
```

Ollama (local model):

```powershell
# one-time pull
ollama pull gpt-oss:20b

$env:AGENT_PROVIDER = "ollama"
$env:OLLAMA_MODEL = "gpt-oss:20b"
```

Optional (for `web_search` tool):

```powershell
$env:SERPAPI_API_KEY = "your_serpapi_key"
```

4. Run the CLI:

```powershell
python -m local_agent
# or, after install:
local-agent
```

Workspace is fixed to `<repo>/workspace` and is auto-created on first run with `memory.md`.

## Discord Bot (Optional)

Set token and run:

```powershell
$env:DISCORD_BOT_TOKEN = "your_discord_bot_token"
python -m local_agent.discord_bot
```

Optional:

```powershell
$env:DISCORD_GUILD_ID = "123456789012345678"
```

For local or private deployment, you can keep bot env vars in `.env.bot` at repo root.
It is auto-loaded on startup. Start from:

```bash
cp .env.bot.example .env.bot
```

## Project Layout

- `src/local_agent/core/session.py`: shared chat/tool orchestration loop.
- `src/local_agent/providers/`: provider integrations (`openrouter`, `ollama`) and provider factory.
- `src/local_agent/transports/cli.py`: CLI transport.
- `src/local_agent/discord_bot.py`: Discord transport (`/ask`, `/reset`, plain message by default, `!reset`).
- `src/local_agent/workspace_paths.py`: workspace path safety helper (`safe_resolve`).
- `src/local_agent/tools/filesystem.py`: consolidated workspace filesystem tool.
- `src/local_agent/tools/plugin_manager.py`: restricted plugin authoring tool for server-local additions.
- `src/local_agent/tools/plugins/`: auto-discovered plugin packages.
- `src/local_agent/tools/web_search.py`: web search integration.
- `src/local_agent/tools/registry.py`: fixed built-in loader, plugin auto-discovery, and tool dispatch map.
- `tests/`: automated tests.
- `.github/workflows/tests.yml`: CI test workflow.

Repo navigation:
- Start with `AGENTS.md`. It contains repo navigation and add-a-tool instructions.

## Test

```powershell
pytest
```

## Troubleshooting

- `No module named local_agent`:
  - Run `pip install -e .` in the repo root.
  - Make sure your virtual environment is activated.
- `local-agent` command not found:
  - The environment where you installed the package is not activated.
  - Use `python -m local_agent` instead.
- `OPENROUTER_API_KEY is not set`:
  - Set `$env:OPENROUTER_API_KEY` (or switch provider to Ollama).
- `Unsupported provider ...`:
  - `AGENT_PROVIDER` must be `openrouter` or `ollama`.
- `ERROR: SERPAPI_API_KEY is not set`:
  - Only needed when the model calls `web_search`.

## Docs

- Agent entrypoint: `AGENTS.md`
- Architecture: `docs/ARCHITECTURE.md`
- Server runbook: `docs/SERVER_RUNBOOK.md`
  - This public copy is intentionally generic. Keep hostnames, usernames, service names, and secret handling details in private ops notes.
