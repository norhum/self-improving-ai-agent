# Agent Guide

Start here before making code changes.

## Reading Order

1. Read this file.
2. Open the primary code file for the task from the map below.
4. If the task can affect deployment or production behavior, read `docs/SERVER_RUNBOOK.md`.

## Repo Navigation

- Core agent loop:
  - `src/local_agent/core/session.py`
- CLI behavior:
  - `src/local_agent/transports/cli.py`
  - `src/local_agent/__main__.py`
- Discord behavior:
  - `src/local_agent/discord_bot.py`
- Tool work:
  - `src/local_agent/tools/*.py`
  - `src/local_agent/tools/registry.py` (unitary discovery)
- Unitary Tool:
  - `src/local_agent/tools/repo.py` (all repo actions)
- Provider behavior:
  - `src/local_agent/providers/factory.py`
  - `src/local_agent/providers/openrouter.py`
  - `src/local_agent/providers/ollama_provider.py`
- Env or config loading:
  - `src/local_agent/settings.py`
  - `.env.bot.example`
  - `README.md`
  - `docs/SERVER_RUNBOOK.md`
- Workspace safety:
  - `src/local_agent/workspace_paths.py`
- Deployment or server docs:
  - `docs/SERVER_RUNBOOK.md`

## Add a Tool

1. Create a new `.py` file in `src/local_agent/tools/`.
2. Follow the pattern of existing tools: define `NAME`, `SCHEMA`, and a tool function.
3. If the tool needs env vars, update `src/local_agent/settings.py`, `.env.bot.example`, `README.md`, and `docs/SERVER_RUNBOOK.md`.
4. If the tool needs dependencies, update `pyproject.toml`.

The system automatically discovers new files in `src/local_agent/tools/` on the next interaction or skip.

Do not edit for a standard plugin addition:
- `src/local_agent/tools/__init__.py`
- `src/local_agent/core/session.py`
- `src/local_agent/providers/openrouter.py`
- `src/local_agent/providers/ollama_provider.py`

## Working Rules

- Treat `workspace/` as runtime state, not source code.
- `mobile/android-companion/` is placeholder scaffolding unless a task explicitly targets mobile work.
- Prefer editing `src/local_agent/`, `docs/`, `README.md`, `pyproject.toml`, and `templates/`.
- Default repo scans should cover the full tracked repo. Prefer `git ls-files` when hidden tracked files matter.

## Guardrails

Allowed by default:
- `src/local_agent/**`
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
