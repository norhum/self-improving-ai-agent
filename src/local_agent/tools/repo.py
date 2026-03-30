import errno
import shutil

from ..self_edit import (
    accept_snapshot,
    describe_snapshot,
    get_project_root,
    request_restart,
    restore_snapshot,
    safe_resolve_repo_path,
    snapshot_for_delete_or_edit,
    snapshot_for_move,
    snapshot_for_write,
    to_repo_relative,
)

NAME = "repo"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "The unified tool for repository exploration, editing, and self-edit lifecycle management. "
            "Use status to see pending changes. Use accept or revert after edits. "
            "Use request_restart if runtime code changed."
        ),
        "parameters": {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Operation to run.",
                    "enum": [
                        "list", "read", "write", "edit", "delete", "mkdir", "move",
                        "status", "accept", "revert", "request_restart"
                    ],
                },
                "path": {
                    "type": "string",
                    "description": "Primary repository-relative path.",
                },
                "to_path": {
                    "type": "string",
                    "description": "Destination repository-relative path for action='move'.",
                },
                "content": {
                    "type": "string",
                    "description": "Text content for action='write'.",
                },
                "mode": {
                    "type": "string",
                    "description": "Write mode for action='write': create (default), overwrite, or append.",
                    "enum": ["create", "overwrite", "append"],
                },
                "old_text": {
                    "type": "string",
                    "description": "Exact text to replace for action='edit'.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text for action='edit'.",
                },
                "replace_all": {
                    "type": "boolean",
                    "description": "Replace all matches for action='edit'.",
                },
                "recursive": {
                    "type": "boolean",
                    "description": "Required for deleting non-empty directories with action='delete'.",
                },
                "missing_ok": {
                    "type": "boolean",
                    "description": "Return success when target path is already missing for action='delete'.",
                },
                "create_dirs": {
                    "type": "boolean",
                    "description": "Create missing parent directories for write, move, or mkdir actions.",
                },
            },
        },
    },
}

MAX_READ_CHARS = 20000
MAX_LIST_ITEMS = 200
VALID_ACTIONS = {
    "list", "read", "write", "edit", "delete", "mkdir", "move",
    "status", "accept", "revert", "request_restart"
}
WRITE_MODES = {"create", "overwrite", "append"}


def _resolve(path: str):
    try:
        return safe_resolve_repo_path(path)
    except ValueError as exc:
        return f"ERROR: {exc}"


def _list(path: str) -> str:
    base = _resolve(path or "")
    if isinstance(base, str):
        return base

    if not base.exists():
        return f"ERROR: directory not found: {path}"
    if not base.is_dir():
        return f"ERROR: not a directory: {path}"

    root = get_project_root()
    items = []
    for child in sorted(base.iterdir(), key=lambda candidate: (candidate.is_file(), candidate.name.lower())):
        rel = child.relative_to(root)
        items.append(f"{'[DIR]' if child.is_dir() else '[FILE]'} {rel}")
        if len(items) >= MAX_LIST_ITEMS:
            items.append("[TRUNCATED]")
            break
    return "\n".join(items) if items else "(empty)"


def _read(path: str) -> str:
    full = _resolve(path)
    if isinstance(full, str):
        return full

    if not full.exists():
        return f"ERROR: file not found: {path}"
    if full.is_dir():
        return f"ERROR: path is a directory: {path}"

    text = full.read_text(encoding="utf-8", errors="replace")
    if len(text) > MAX_READ_CHARS:
        return text[:MAX_READ_CHARS] + "\n\n[TRUNCATED]"
    return text


def _write(path: str, content: str, mode: str, create_dirs: bool) -> str:
    full = _resolve(path)
    if isinstance(full, str):
        return full

    normalized_mode = (mode or "").strip().lower()
    if normalized_mode not in WRITE_MODES:
        return "ERROR: invalid mode. Use create, overwrite, or append."

    root = get_project_root()
    if full == root:
        return "ERROR: path is the repository root."
    if full.exists() and full.is_dir():
        return f"ERROR: path is a directory: {path}"

    if normalized_mode == "create" and full.exists():
        return f"ERROR: file already exists: {path}. Use mode='overwrite' or mode='append'."
    if normalized_mode == "overwrite" and not full.exists():
        return f"ERROR: file not found for overwrite: {path}"
    if normalized_mode == "append" and not full.exists():
        return f"ERROR: file not found for append: {path}"

    parent = full.parent
    if not parent.exists():
        if create_dirs:
            snapshot_for_write(path, create_dirs=True)
            parent.mkdir(parents=True, exist_ok=True)
        else:
            rel_parent = parent.relative_to(root)
            return f"ERROR: parent directory not found: {rel_parent}"
    elif not parent.is_dir():
        return f"ERROR: parent path is not a directory: {parent}"
    else:
        snapshot_for_write(path, create_dirs=False)

    try:
        if normalized_mode == "create":
            full.write_text(content, encoding="utf-8")
            verb = "created"
        elif normalized_mode == "overwrite":
            full.write_text(content, encoding="utf-8")
            verb = "overwrote"
        else:
            with full.open("a", encoding="utf-8") as handle:
                handle.write(content)
            verb = "appended"
    except OSError as exc:
        return f"ERROR: write failed: {exc}"

    rel = full.relative_to(root)
    return f"OK: {verb} {len(content)} chars at {rel}"


def _edit(path: str, old_text: str, new_text: str, replace_all: bool) -> str:
    full = _resolve(path)
    if isinstance(full, str):
        return full

    if not full.exists():
        return f"ERROR: file not found: {path}"
    if full.is_dir():
        return f"ERROR: path is a directory: {path}"
    if not old_text:
        return "ERROR: old_text must be non-empty."

    data = full.read_text(encoding="utf-8", errors="replace")
    count = data.count(old_text)
    if count == 0:
        return "ERROR: old_text not found."
    if count > 1 and not replace_all:
        return (
            f"ERROR: old_text matched {count} locations. "
            "Set replace_all=true or use a more specific old_text."
        )

    snapshot_for_delete_or_edit(path)
    updated = data.replace(old_text, new_text) if replace_all else data.replace(old_text, new_text, 1)
    if updated == data:
        return "OK: no changes made."

    try:
        full.write_text(updated, encoding="utf-8")
    except OSError as exc:
        return f"ERROR: edit failed: {exc}"

    replacements = count if replace_all else 1
    suffix = "" if replacements == 1 else "s"
    return f"OK: edited {to_repo_relative(full)} ({replacements} replacement{suffix})."


def _delete(path: str, recursive: bool, missing_ok: bool) -> str:
    full = _resolve(path)
    if isinstance(full, str):
        return full

    root = get_project_root()
    if full == root:
        return "ERROR: refusing to delete repository root."
    if not full.exists():
        return f"OK: already missing: {path}" if missing_ok else f"ERROR: path not found: {path}"

    snapshot_for_delete_or_edit(path)
    rel = full.relative_to(root)

    try:
        if full.is_dir():
            if recursive:
                shutil.rmtree(full)
            else:
                full.rmdir()
            return f"OK: deleted directory {rel}"

        full.unlink()
        return f"OK: deleted file {rel}"
    except OSError as exc:
        if full.is_dir() and not recursive:
            return f"ERROR: directory not empty: {path}. Set recursive=true to delete recursively."
        return f"ERROR: delete failed: {exc}"


def _mkdir(path: str, create_dirs: bool) -> str:
    full = _resolve(path)
    if isinstance(full, str):
        return full

    root = get_project_root()
    if full == root:
        return "ERROR: path is the repository root."
    if full.exists():
        if full.is_dir():
            return f"ERROR: directory already exists: {path}"
        return f"ERROR: path exists and is not a directory: {path}"

    parent = full.parent
    if not parent.exists() and not create_dirs:
        rel_parent = parent.relative_to(root)
        return f"ERROR: parent directory not found: {rel_parent}"
    if parent.exists() and not parent.is_dir():
        return f"ERROR: parent path is not a directory: {parent}"

    snapshot_for_write(path, create_dirs=create_dirs)

    try:
        full.mkdir(parents=create_dirs, exist_ok=False)
    except OSError as exc:
        return f"ERROR: mkdir failed: {exc}"

    return f"OK: created directory {to_repo_relative(full)}"


def _move(path: str, to_path: str, create_dirs: bool) -> str:
    source = _resolve(path)
    if isinstance(source, str):
        return source

    root = get_project_root()
    if source == root:
        return "ERROR: refusing to move repository root."
    if not source.exists():
        return f"ERROR: path not found: {path}"

    dest = _resolve(to_path)
    if isinstance(dest, str):
        return dest
    if dest == root:
        return "ERROR: destination cannot be repository root."
    if dest.exists():
        return f"ERROR: destination already exists: {to_path}"

    parent = dest.parent
    if not parent.exists():
        if not create_dirs:
            rel_parent = parent.relative_to(root)
            return f"ERROR: destination parent directory not found: {rel_parent}"
    elif not parent.is_dir():
        return f"ERROR: destination parent path is not a directory: {parent}"

    snapshot_for_move(path, to_path, create_dirs=create_dirs)

    if not parent.exists() and create_dirs:
        parent.mkdir(parents=True, exist_ok=True)

    try:
        source.rename(dest)
    except OSError as exc:
        is_cross_device = exc.errno == errno.EXDEV or getattr(exc, "winerror", None) == 17
        if not is_cross_device:
            return f"ERROR: move failed: {exc}"
        try:
            shutil.move(str(source), str(dest))
        except (OSError, shutil.Error) as move_error:
            return f"ERROR: move failed: {move_error}"

    return f"OK: moved {to_repo_relative(source)} -> {to_repo_relative(dest)}"


def repo(
    action: str,
    path: str = "",
    to_path: str = "",
    content: str = "",
    mode: str = "create",
    old_text: str = "",
    new_text: str = "",
    replace_all: bool = False,
    recursive: bool = False,
    missing_ok: bool = False,
    create_dirs: bool = False,
) -> str:
    """Run repository filesystem actions with repository boundary checks."""
    normalized_action = (action or "").strip().lower()
    if normalized_action not in VALID_ACTIONS:
        allowed = ", ".join(sorted(VALID_ACTIONS))
        return f"ERROR: invalid action. Use one of: {allowed}."

    if normalized_action == "status":
        return describe_snapshot()
    if normalized_action == "accept":
        return accept_snapshot()
    if normalized_action == "revert":
        return restore_snapshot()
    if normalized_action == "request_restart":
        return request_restart()

    if normalized_action == "list":
        return _list(path)

    if not path:
        return f"ERROR: path is required for action='{normalized_action}'."

    if normalized_action == "read":
        return _read(path)
    if normalized_action == "write":
        return _write(path=path, content=content, mode=mode, create_dirs=create_dirs)
    if normalized_action == "edit":
        return _edit(path=path, old_text=old_text, new_text=new_text, replace_all=replace_all)
    if normalized_action == "delete":
        return _delete(path=path, recursive=recursive, missing_ok=missing_ok)
    if normalized_action == "mkdir":
        return _mkdir(path=path, create_dirs=create_dirs)
    if normalized_action == "move":
        if not to_path:
            return "ERROR: to_path is required for action='move'."
        return _move(path=path, to_path=to_path, create_dirs=create_dirs)

    return "ERROR: unhandled action."
