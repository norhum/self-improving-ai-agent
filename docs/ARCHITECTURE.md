# Architecture

This document describes the current architecture of the repository.

## Runtime Modes

The project has two runtime modes that share the same core agent loop:

1. CLI mode
   - `python -m local_agent` -> `src/local_agent/__main__.py` -> `run_cli()` in `src/local_agent/transports/cli.py`
2. Discord bot mode
   - `python -m local_agent.discord_bot` -> `src/local_agent/discord_bot.py`
   - Supports slash commands: `/ask`, `/reset`
   - Supports plain-message prompts by default; keeps reset command fallback: `!reset`

## Core Agent Loop (Shared Logic)

`src/local_agent/core/session.py` provides the reusable orchestration logic used by both CLI and Discord:

1. Build initial system messages with:
   - tool usage guide from registry
   - current `memory.md` content (truncated if large)
2. Send messages through `src/local_agent/providers/factory.py` to the configured provider:
   - OpenRouter implementation: `src/local_agent/providers/openrouter.py`
   - Ollama implementation: `src/local_agent/providers/ollama_provider.py`
3. If model returns tool calls:
   - parse arguments
   - resolve the current discovered tool implementations and execute the mapped Python functions
   - append tool outputs to message history
4. Repeat until a final assistant text answer is produced or `MAX_TOOL_ROUNDS` is exceeded.

## Module Boundaries

- `src/local_agent/core/`: provider-agnostic chat/tool orchestration.
- `src/local_agent/providers/`: model API integrations and provider selection.
- `src/local_agent/transports/`: user I/O surfaces (CLI today; Discord currently lives in `src/local_agent/discord_bot.py`).

## Discord Flow

`src/local_agent/discord_bot.py` wraps the shared loop for Discord interaction:

1. On startup, bot logs in and attempts slash-command sync.
   - If `DISCORD_GUILD_ID` is set, sync is targeted to that guild for faster command availability.
   - Otherwise global sync is used.
2. For `/ask` or plain message, bot:
   - resolves a conversation key (channel-first, user fallback)
   - loads or creates message history for that key
   - runs one agent turn in a background thread
   - sends chunked replies to stay under Discord message limits
3. For `/reset` or `!reset`, bot resets only that conversation history key.

## Tools and Safety Boundaries

Registered tools are loaded by `src/local_agent/tools/registry.py` from a fixed set of built-in modules plus auto-discovered plugin packages in `src/local_agent/tools/plugins/`:

- `filesystem` (`src/local_agent/tools/filesystem.py`)
  - actions: `list`, `read`, `write`, `edit`, `delete`, `mkdir`, `move`
  - all paths are resolved through `safe_resolve()` and constrained to the fixed workspace directory (`<repo>/workspace`)
- `plugin_manager` (`src/local_agent/tools/plugin_manager.py`)
  - read-only access to built-in tool examples and `templates/tool/`
  - write access only under `src/local_agent/tools/plugins/`
  - intended for server-local plugin additions without editing the registry
- `web_search` (`src/local_agent/tools/web_search.py`)
  - uses SerpApi for external search (`SERPAPI_API_KEY`)

Workspace path safety is centralized in `src/local_agent/workspace_paths.py`.

## Configuration Surface

Core settings are loaded from `src/local_agent/settings.py`:

- `AGENT_PROVIDER`, `OPENROUTER_MODEL`, `OPENROUTER_API_KEY`, `OLLAMA_MODEL`
- `WORKSPACE` is fixed to `<repo>/workspace`
- `MEMORY_FILE` (`<workspace>/memory.md`)
- `SERPAPI_API_KEY`
- `MAX_TOOL_ROUNDS`
- `.env.bot` at repo root is loaded automatically (KEY=VALUE format) without overriding already-set process env values.

Discord-only environment variables (read in `src/local_agent/discord_bot.py`):

- `DISCORD_BOT_TOKEN` (required)
- `DISCORD_GUILD_ID` (optional, improves slash-command sync speed for a specific server)

## CI and Deployment

Current workflow files:

- `.github/workflows/tests.yml`
  - runs `pytest` across Python 3.10, 3.11, 3.12

Deployment automation for a live host is intentionally not tracked in this public repo.
Keep infrastructure-specific workflows, host details, SSH material, and secret names in private ops tooling or a separate private repository.

## Persistent State

State is currently split into:

- In-memory conversation history per Discord conversation key (`channel_histories`)
- File-based durable memory in workspace (`memory.md`)

No external database is used.

## Current Limits

- No structured logging pipeline (service logs are through system journal when deployed).
- No dedicated Discord integration tests yet.
- No retry/backoff strategy for model/web tool requests beyond basic exception handling.
