import errno
import shutil

from ..workspace_paths import get_workspace, safe_resolve

NAME = "filesystem"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Manipulate files and folders in the workspace using one action-based tool.",
        "parameters": {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Operation to run.",
                    "enum": ["list", "read", "write", "edit", "delete", "mkdir", "move"],
                },
                "path": {
                    "type": "string",
                    "description": "Primary relative path in workspace.",
                },
                "to_path": {
                    "type": "string",
                    "description": "Destination relative path for action='move'.",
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
                    "description": "Create missing parent directories for write/move/mkdir actions.",
                },
            },
        },
    },
}

MAX_READ_CHARS = 20000
MAX_LIST_ITEMS = 200
VALID_ACTIONS = {"list", "read", "write", "edit", "delete", "mkdir", "move"}
WRITE_MODES = {"create", "overwrite", "append"}


def _resolve(path: str):
    try:
        return safe_resolve(path)
    except ValueError as e:
        return f"ERROR: {e}"


def _list(path: str) -> str:
    base = _resolve(path or "")
    if isinstance(base, str):
        return base

    if not base.exists():
        return f"ERROR: directory not found: {path}"
    if not base.is_dir():
        return f"ERROR: not a directory: {path}"

    workspace = get_workspace()
    items = []
    for p in sorted(base.iterdir(), key=lambda x: (x.is_file(), x.name.lower())):
        rel = p.relative_to(workspace)
        items.append(f"{'[DIR]' if p.is_dir() else '[FILE]'} {rel}")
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

    data = full.read_text(encoding="utf-8", errors="replace")
    if len(data) > MAX_READ_CHARS:
        return data[:MAX_READ_CHARS] + "\n\n[TRUNCATED]"
    return data


def _write(path: str, content: str, mode: str, create_dirs: bool) -> str:
    full = _resolve(path)
    if isinstance(full, str):
        return full

    mode = (mode or "").strip().lower()
    if mode not in WRITE_MODES:
        return "ERROR: invalid mode. Use create, overwrite, or append."

    workspace = get_workspace()
    if full == workspace:
        return "ERROR: path is the workspace root."
    if full.exists() and full.is_dir():
        return f"ERROR: path is a directory: {path}"

    parent = full.parent
    if not parent.exists():
        if create_dirs:
            parent.mkdir(parents=True, exist_ok=True)
        else:
            rel_parent = parent.relative_to(workspace)
            return f"ERROR: parent directory not found: {rel_parent}"
    elif not parent.is_dir():
        return f"ERROR: parent path is not a directory: {parent}"

    try:
        if mode == "create":
            if full.exists():
                return f"ERROR: file already exists: {path}. Use mode='overwrite' or mode='append'."
            full.write_text(content, encoding="utf-8")
            verb = "created"
        elif mode == "overwrite":
            if not full.exists():
                return f"ERROR: file not found for overwrite: {path}"
            full.write_text(content, encoding="utf-8")
            verb = "overwrote"
        else:
            if not full.exists():
                return f"ERROR: file not found for append: {path}"
            with full.open("a", encoding="utf-8") as f:
                f.write(content)
            verb = "appended"
    except OSError as e:
        return f"ERROR: write failed: {e}"

    rel = full.relative_to(workspace)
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

    updated = data.replace(old_text, new_text) if replace_all else data.replace(old_text, new_text, 1)
    if updated == data:
        return "OK: no changes made."

    try:
        full.write_text(updated, encoding="utf-8")
    except OSError as e:
        return f"ERROR: edit failed: {e}"

    workspace = get_workspace()
    rel = full.relative_to(workspace)
    replacements = count if replace_all else 1
    suffix = "" if replacements == 1 else "s"
    return f"OK: edited {rel} ({replacements} replacement{suffix})."


def _delete(path: str, recursive: bool, missing_ok: bool) -> str:
    full = _resolve(path)
    if isinstance(full, str):
        return full

    workspace = get_workspace()
    if full == workspace:
        return "ERROR: refusing to delete workspace root."
    if not full.exists():
        return f"OK: already missing: {path}" if missing_ok else f"ERROR: path not found: {path}"

    rel = full.relative_to(workspace)
    try:
        if full.is_dir():
            if recursive:
                shutil.rmtree(full)
            else:
                full.rmdir()
            return f"OK: deleted directory {rel}"

        full.unlink()
        return f"OK: deleted file {rel}"
    except OSError as e:
        if full.is_dir() and not recursive:
            return f"ERROR: directory not empty: {path}. Set recursive=true to delete recursively."
        return f"ERROR: delete failed: {e}"


def _mkdir(path: str, create_dirs: bool) -> str:
    full = _resolve(path)
    if isinstance(full, str):
        return full

    workspace = get_workspace()
    if full == workspace:
        return "ERROR: path is the workspace root."
    if full.exists():
        if full.is_dir():
            return f"ERROR: directory already exists: {path}"
        return f"ERROR: path exists and is not a directory: {path}"

    parent = full.parent
    if not parent.exists() and not create_dirs:
        rel_parent = parent.relative_to(workspace)
        return f"ERROR: parent directory not found: {rel_parent}"
    if parent.exists() and not parent.is_dir():
        return f"ERROR: parent path is not a directory: {parent}"

    try:
        full.mkdir(parents=create_dirs, exist_ok=False)
    except OSError as e:
        return f"ERROR: mkdir failed: {e}"

    rel = full.relative_to(workspace)
    return f"OK: created directory {rel}"


def _move(path: str, to_path: str, create_dirs: bool) -> str:
    source = _resolve(path)
    if isinstance(source, str):
        return source

    workspace = get_workspace()
    if source == workspace:
        return "ERROR: refusing to move workspace root."
    if not source.exists():
        return f"ERROR: path not found: {path}"

    dest = _resolve(to_path)
    if isinstance(dest, str):
        return dest
    if dest == workspace:
        return "ERROR: destination cannot be workspace root."
    if dest.exists():
        return f"ERROR: destination already exists: {to_path}"

    parent = dest.parent
    if not parent.exists():
        if create_dirs:
            parent.mkdir(parents=True, exist_ok=True)
        else:
            rel_parent = parent.relative_to(workspace)
            return f"ERROR: destination parent directory not found: {rel_parent}"
    elif not parent.is_dir():
        return f"ERROR: destination parent path is not a directory: {parent}"

    try:
        source.rename(dest)
    except OSError as e:
        is_cross_device = e.errno == errno.EXDEV or getattr(e, "winerror", None) == 17
        if not is_cross_device:
            return f"ERROR: move failed: {e}"
        try:
            shutil.move(str(source), str(dest))
        except (OSError, shutil.Error) as move_error:
            return f"ERROR: move failed: {move_error}"

    src_rel = source.relative_to(workspace)
    dst_rel = dest.relative_to(workspace)
    return f"OK: moved {src_rel} -> {dst_rel}"


def filesystem(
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
    """Run filesystem actions with workspace boundary checks."""
    normalized_action = (action or "").strip().lower()
    if normalized_action not in VALID_ACTIONS:
        allowed = ", ".join(sorted(VALID_ACTIONS))
        return f"ERROR: invalid action. Use one of: {allowed}."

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
