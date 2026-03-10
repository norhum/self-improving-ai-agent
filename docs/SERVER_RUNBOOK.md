# Server Runbook

This public repo keeps deployment guidance intentionally generic. Do not commit hostnames, usernames, IPs, service names, absolute server paths, SSH material, captured env values, or incident snapshots here.

Keep environment-specific operations notes in a private document or private infrastructure repository.

## Scope

Use this file as a checklist for changes that can affect a live deployment:

- `.env.bot.example`
- `src/local_agent/settings.py`
- `src/local_agent/discord_bot.py`
- `src/local_agent/providers/`
- `src/local_agent/tools/`
- `docs/SERVER_RUNBOOK.md`
- any deployment workflow kept outside this public repo

## Private Material To Keep Out of Git

- hostnames and IP addresses
- SSH usernames, keys, and known-host entries
- service unit names and full unit files
- absolute server paths
- `.env.bot` contents and all runtime secret values
- one-off production snapshots, incident logs, and commit-to-host mappings

## Pre-Deploy Checklist

1. Run `pytest -q`.
2. Review changes to settings, provider, Discord, and tool code.
3. Confirm any new environment variables were added to `.env.bot.example`, `README.md`, and `src/local_agent/settings.py`.
4. Update your private deployment notes if the live environment needs a new secret, path, or service change.

## Generic Deploy Flow

1. Pull the target revision onto the server.
2. Activate the deployment virtual environment.
3. Install or update the package.
4. Restart the bot service.
5. Run the verification steps below.

Example placeholders:

```bash
cd <app-dir>
git pull origin main
. <venv-activate-script>
python -m pip install -e .
sudo systemctl restart <service-name>
```

## Verification

Run checks appropriate for your host:

```bash
sudo systemctl status <service-name> --no-pager
journalctl -u <service-name> -n 120 --no-pager
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD
git status --short
```

Confirm:

- the service is running without restart loops
- the deployed branch and commit are the expected ones
- the working tree is clean unless you are intentionally testing a local-only patch
- the bot can answer a test `/ask`, handle a plain message, and confirm `/reset`

## Rollback

Preferred rollback:

1. Revert the bad commit on the main branch.
2. Redeploy the reverted revision using your private deployment process.
3. Re-run the verification checks.

Emergency rollback on the server:

```bash
cd <app-dir>
git log --oneline -n 10
git checkout <known-good-commit>
. <venv-activate-script>
python -m pip install -e .
sudo systemctl restart <service-name>
```

Notes:

- this leaves the server in a detached HEAD state
- reconcile the host back to the intended branch after the incident is contained
- avoid editing private env files unless the incident is secret-related

## Common Failure Checks

- missing or invalid Discord token:
  - verify the private env file used by the service
  - inspect recent service logs for login failures
- provider or search API failures:
  - verify the configured provider, model, and required API keys in private env management
  - confirm newly introduced env vars were propagated to the live environment
- service restart loop:
  - inspect service status and recent logs
  - confirm dependencies still install with `python -m pip install -e .`
- slash commands missing:
  - verify any configured guild override
  - inspect sync-related logs

## Public Repo Rule

If you need to document a real hostname, service file, server path, or secret name, put it in a private system instead of this repository.
