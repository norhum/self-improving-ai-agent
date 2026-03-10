# Agent Guide

Start here before making code changes.

## Reading Order

1. Read this file.
2. Open the primary code file for the task from the map below.
3. Open the matching test file before editing behavior.
4. If the task can affect deployment or production behavior, read `docs/SERVER_RUNBOOK.md`.
5. Run `pytest -q` after code changes.

## Repo Navigation

- Core agent loop:
  - `src/local_agent/core/session.py`
  - `tests/test_agent.py`
- CLI behavior:
  - `src/local_agent/transports/cli.py`
  - `src/local_agent/__main__.py`
  - `tests/test_cli.py`
- Discord behavior:
  - `src/local_agent/discord_bot.py`
  - `tests/test_discord_bot.py`
- Tool work:
  - `src/local_agent/tools/*.py`
  - `src/local_agent/tools/plugins/<tool_name>/__init__.py`
  - `src/local_agent/tools/registry.py`
  - `tests/test_<tool>.py`
- Provider behavior:
  - `src/local_agent/providers/factory.py`
  - `src/local_agent/providers/openrouter.py`
  - `src/local_agent/providers/ollama_provider.py`
  - `tests/test_agent.py`
- Env or config loading:
  - `src/local_agent/settings.py`
  - `.env.bot.example`
  - `README.md`
  - `docs/SERVER_RUNBOOK.md`
  - `tests/test_settings.py`
- Workspace safety:
  - `src/local_agent/workspace_paths.py`
  - `src/local_agent/tools/filesystem.py`
  - `tests/test_shared.py`
  - `tests/test_filesystem.py`
- Deployment or server docs:
  - `.github/workflows/*.yml`
  - `docs/SERVER_RUNBOOK.md`

## Add a Tool

1. Copy `templates/tool/plugin_name/` to `src/local_agent/tools/plugins/<tool_name>/`.
2. Rename `__init__.py.template` to `__init__.py`.
3. Replace the placeholders and implement the plugin.
4. Do not edit `src/local_agent/tools/registry.py` for a standard plugin addition. It auto-discovers tool packages from `src/local_agent/tools/plugins/`.
5. Copy `templates/tool/test_tool_name.py.template` to `tests/test_<tool_name>.py` if you want repo-level test coverage for a promoted or reviewed tool.
6. If the tool needs env vars, update `src/local_agent/settings.py`, `.env.bot.example`, `README.md`, and `docs/SERVER_RUNBOOK.md`.
7. If the tool needs dependencies, update `pyproject.toml`.
8. Run `pytest -q`.

Do not edit for a standard plugin addition:
- `src/local_agent/tools/__init__.py`
- `src/local_agent/core/session.py`
- `src/local_agent/tools/registry.py`
- `src/local_agent/providers/openrouter.py`
- `src/local_agent/providers/ollama_provider.py`

## Working Rules

- Treat `workspace/` as runtime state, not source code.
- `mobile/android-companion/` is placeholder scaffolding unless a task explicitly targets mobile work.
- Prefer editing `src/local_agent/`, `tests/`, `docs/`, `README.md`, `pyproject.toml`, and `templates/`.
- Default repo scans should cover the full tracked repo. Prefer `git ls-files` when hidden tracked files matter.

## Guardrails

Allowed by default:
- `src/local_agent/**`
- `tests/**`
- `docs/**`
- `README.md`
- `pyproject.toml`
- `templates/**`

Require task-level justification:
- `.github/workflows/**`
- `.env.bot.example`
- `docs/SERVER_RUNBOOK.md`
- `workspace/**`

Never edit from repo automation:
- Server-side files outside this repo, including live env files and service definitions

## High-Risk Surfaces

- `.github/workflows/**`
- `.env.bot.example`
- `src/local_agent/settings.py`
- `src/local_agent/discord_bot.py`
- `docs/SERVER_RUNBOOK.md`
