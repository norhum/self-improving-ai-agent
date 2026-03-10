import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import settings

MAX_CHECK_OUTPUT_CHARS = 12000
MAX_CHECK_SECONDS = 120
BLOCKED_TOP_LEVEL = {
    ".git",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "env",
    "venv",
    "workspace",
}
BLOCKED_EXACT_PATHS = {".env.bot"}


def get_project_root() -> Path:
    return settings.PROJECT_ROOT.resolve()


def get_state_file() -> Path:
    return settings.SELF_EDIT_STATE_FILE


def safe_resolve_repo_path(rel_path: str) -> Path:
    rel = Path(rel_path or ".")
    if rel.is_absolute():
        raise ValueError("Absolute paths not allowed.")

    root = get_project_root()
    full = (root / rel).resolve()

    try:
        relative = full.relative_to(root)
    except ValueError as exc:
        raise ValueError("Path escapes repository.") from exc

    relative_text = relative.as_posix()
    if relative_text in BLOCKED_EXACT_PATHS:
        raise ValueError(f"Path is blocked: {relative_text}")

    if relative.parts and relative.parts[0] in BLOCKED_TOP_LEVEL:
        raise ValueError(f"Path is blocked: {relative.parts[0]}")

    return full


def to_repo_relative(path: Path) -> str:
    return path.relative_to(get_project_root()).as_posix()


def _default_state() -> dict:
    return {"version": 1, "snapshot": None}


def load_state() -> dict:
    state_file = get_state_file()
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
    except OSError:
        return _default_state()
    except json.JSONDecodeError:
        return _default_state()

    if not isinstance(data, dict):
        return _default_state()
    if "snapshot" not in data:
        data["snapshot"] = None
    return data


def save_state(state: dict) -> None:
    state_file = get_state_file()
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _capture_existing_path(path: Path) -> dict:
    if not path.exists():
        return {"kind": "missing"}
    if path.is_dir():
        return {"kind": "dir"}
    return {
        "kind": "file",
        "content": path.read_text(encoding="utf-8", errors="replace"),
    }


def _ensure_snapshot() -> tuple[dict, dict]:
    state = load_state()
    snapshot = state.get("snapshot")
    if snapshot is None:
        snapshot = {
            "created_at": _now_iso(),
            "paths": {},
            "checks_passed": False,
            "restart_requested": False,
        }
        state["snapshot"] = snapshot
    return state, snapshot


def _expand_existing_tree(rel_path: str) -> list[str]:
    full = safe_resolve_repo_path(rel_path)
    if not full.exists() or not full.is_dir():
        return [to_repo_relative(full)]

    rels = [to_repo_relative(full)]
    for child in sorted(full.rglob("*")):
        rels.append(to_repo_relative(child))
    return rels


def _collect_missing_ancestors(rel_path: str) -> list[str]:
    full = safe_resolve_repo_path(rel_path)
    root = get_project_root()
    missing = []
    current = full.parent

    while current != root and not current.exists():
        missing.append(to_repo_relative(current))
        current = current.parent

    missing.reverse()
    return missing


def snapshot_paths(rel_paths: list[str]) -> None:
    state, snapshot = _ensure_snapshot()
    changed = False

    for rel_path in rel_paths:
        if rel_path in snapshot["paths"]:
            continue
        full = safe_resolve_repo_path(rel_path)
        snapshot["paths"][rel_path] = _capture_existing_path(full)
        changed = True

    if changed:
        snapshot["checks_passed"] = False
        save_state(state)


def snapshot_for_write(rel_path: str, *, create_dirs: bool = False) -> None:
    paths = [rel_path]
    if create_dirs:
        paths.extend(_collect_missing_ancestors(rel_path))
    snapshot_paths(paths)


def snapshot_for_delete_or_edit(rel_path: str) -> None:
    snapshot_paths(_expand_existing_tree(rel_path))


def snapshot_for_move(source_rel: str, dest_rel: str, *, create_dirs: bool = False) -> None:
    paths = _expand_existing_tree(source_rel)
    paths.append(dest_rel)
    if create_dirs:
        paths.extend(_collect_missing_ancestors(dest_rel))
    snapshot_paths(paths)


def describe_snapshot() -> str:
    snapshot = load_state().get("snapshot")
    if not snapshot:
        return "No pending self-edit snapshot."

    path_count = len(snapshot.get("paths") or {})
    checks_passed = bool(snapshot.get("checks_passed"))
    restart_requested = bool(snapshot.get("restart_requested"))
    created_at = snapshot.get("created_at") or "(unknown)"
    checks_text = "yes" if checks_passed else "no"
    restart_text = "yes" if restart_requested else "no"
    return (
        f"Pending self-edit snapshot from {created_at}. "
        f"Tracked paths: {path_count}. Checks passed: {checks_text}. Restart requested: {restart_text}."
    )


def accept_snapshot() -> str:
    state = load_state()
    if not state.get("snapshot"):
        return "ERROR: no pending self-edit snapshot."

    state["snapshot"] = None
    save_state(state)
    return "OK: accepted pending self-edit snapshot."


def _remove_path(path: Path) -> None:
    if not path.exists():
        return
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def restore_snapshot() -> str:
    state = load_state()
    snapshot = state.get("snapshot")
    if not snapshot:
        return "ERROR: no pending self-edit snapshot."

    items = sorted(
        snapshot.get("paths", {}).items(),
        key=lambda item: len(Path(item[0]).parts),
        reverse=True,
    )

    for rel_path, record in items:
        full = safe_resolve_repo_path(rel_path)
        kind = record.get("kind")

        if kind == "missing":
            _remove_path(full)
            continue

        if kind == "dir":
            if full.exists() and not full.is_dir():
                _remove_path(full)
            full.mkdir(parents=True, exist_ok=True)
            continue

        if kind == "file":
            if full.exists() and full.is_dir():
                _remove_path(full)
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text(record.get("content", ""), encoding="utf-8")
            continue

        raise RuntimeError(f"Unsupported snapshot record kind: {kind}")

    state["snapshot"] = None
    save_state(state)
    return f"OK: restored pending self-edit snapshot ({len(items)} tracked paths)."


def request_restart() -> str:
    state = load_state()
    snapshot = state.get("snapshot")
    if not snapshot:
        return "ERROR: no pending self-edit snapshot."
    if not snapshot.get("checks_passed"):
        return "ERROR: checks have not passed for the pending self-edit snapshot."

    snapshot["restart_requested"] = True
    save_state(state)
    return "OK: restart requested. The bot will restart after this reply is sent."


def consume_restart_request() -> bool:
    state = load_state()
    snapshot = state.get("snapshot")
    if not snapshot or not snapshot.get("restart_requested"):
        return False

    snapshot["restart_requested"] = False
    save_state(state)
    return True


def _truncate_output(text: str) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) <= MAX_CHECK_OUTPUT_CHARS:
        return cleaned
    return cleaned[:MAX_CHECK_OUTPUT_CHARS] + "\n\n[TRUNCATED]"


def run_checks() -> str:
    command = [sys.executable, "-m", "pytest", "-q"]

    try:
        completed = subprocess.run(
            command,
            cwd=get_project_root(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=MAX_CHECK_SECONDS,
        )
    except subprocess.TimeoutExpired:
        revert_summary = restore_snapshot() if load_state().get("snapshot") else "No revert needed."
        return (
            f"ERROR: checks timed out after {MAX_CHECK_SECONDS} seconds.\n"
            f"{revert_summary}"
        )
    except OSError as exc:
        revert_summary = restore_snapshot() if load_state().get("snapshot") else "No revert needed."
        return f"ERROR: failed to run checks: {exc}\n{revert_summary}"

    combined_output = "\n".join(
        part for part in [completed.stdout.strip(), completed.stderr.strip()] if part
    ).strip()
    output = _truncate_output(combined_output)

    if completed.returncode == 0:
        state = load_state()
        snapshot = state.get("snapshot")
        if snapshot:
            snapshot["checks_passed"] = True
            save_state(state)
        if output:
            return f"OK: checks passed.\n{output}"
        return "OK: checks passed."

    if load_state().get("snapshot"):
        revert_summary = restore_snapshot()
        if output:
            return f"ERROR: checks failed. Pending self-edit snapshot was reverted.\n{output}\n{revert_summary}"
        return f"ERROR: checks failed. Pending self-edit snapshot was reverted.\n{revert_summary}"

    if output:
        return f"ERROR: checks failed.\n{output}"
    return "ERROR: checks failed."
