from pathlib import Path
import re

from ..settings import PROJECT_ROOT

NAME = "plugin_manager"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Inspect built-in tools and templates, then scaffold or edit "
            "server-local plugins under src/local_agent/tools/plugins/."
        ),
        "parameters": {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Operation to run.",
                    "enum": ["list", "read", "write", "mkdir", "scaffold"],
                },
                "area": {
                    "type": "string",
                    "description": "Read/list area. Use tools, plugins, or templates.",
                    "enum": ["tools", "plugins", "templates"],
                },
                "path": {
                    "type": "string",
                    "description": "Relative path inside the selected area or plugins root.",
                },
                "content": {
                    "type": "string",
                    "description": "Text content for action='write'.",
                },
                "mode": {
                    "type": "string",
                    "description": "Write mode for action='write': create, overwrite, or append.",
                    "enum": ["create", "overwrite", "append"],
                },
                "create_dirs": {
                    "type": "boolean",
                    "description": "Create missing parent directories for write/mkdir actions.",
                },
                "plugin_name": {
                    "type": "string",
                    "description": "Plugin package name for action='scaffold'.",
                },
            },
        },
    },
}

TOOLS_ROOT = Path(__file__).resolve().parent
PLUGINS_ROOT = TOOLS_ROOT / "plugins"
TEMPLATES_ROOT = PROJECT_ROOT / "templates" / "tool"
PLUGIN_TEMPLATE_FILE = TEMPLATES_ROOT / "plugin_name" / "__init__.py.template"
MAX_READ_CHARS = 20000
MAX_LIST_ITEMS = 200
VALID_WRITE_MODES = {"create", "overwrite", "append"}
VALID_PLUGIN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ROOT_SKIP_NAMES = {"__init__", "registry", "plugins"}


def _resolve(root: Path, rel_path: str, *, allow_root: bool = False) -> Path:
    path = Path(rel_path or ".")
    if path.is_absolute():
        raise ValueError("Absolute paths not allowed.")

    resolved_root = root.resolve()
    full = (resolved_root / path).resolve()
    try:
        full.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError("Path escapes allowed area.") from exc

    if not allow_root and full == resolved_root:
        raise ValueError("Path is the area root.")

    return full


def _read_root(area: str) -> Path:
    normalized = (area or "").strip().lower()
    if normalized == "tools":
        return TOOLS_ROOT
    if normalized == "plugins":
        return PLUGINS_ROOT
    if normalized == "templates":
        return TEMPLATES_ROOT
    raise ValueError("invalid area. Use tools, plugins, or templates.")


def _existing_tool_names() -> set[str]:
    """Return current built-in module names plus plugin package names."""
    names = set()

    if TOOLS_ROOT.exists():
        for item in TOOLS_ROOT.iterdir():
            if item.name == "__pycache__":
                continue
            if item.is_file() and item.suffix == ".py" and item.stem not in ROOT_SKIP_NAMES:
                names.add(item.stem)
            elif item.is_dir() and item.name not in ROOT_SKIP_NAMES:
                names.add(item.name)

    if PLUGINS_ROOT.exists():
        for item in PLUGINS_ROOT.iterdir():
            if item.is_dir() and item.name != "__pycache__":
                names.add(item.name)

    return names


def _validate_plugin_write_path(path: Path) -> None:
    """Reject writes that target the plugins package root instead of a plugin package."""
    parts = path.parts
    if not parts:
        raise ValueError("Path must target a plugin package.")
    if len(parts) == 1 and path.name == "__init__.py":
        raise ValueError("Refusing to modify the plugins package root.")
    if len(parts) == 1 and path.suffix == ".py":
        raise ValueError("Write paths must be inside a plugin package directory.")


def _validate_plugin_dir_path(path: Path) -> None:
    """Reject mkdir targets that would create or modify the plugins package root."""
    if not path.parts:
        raise ValueError("Path must target a plugin package directory.")


def _list(area: str, path: str) -> str:
    try:
        target = _resolve(_read_root(area), path, allow_root=True)
    except ValueError as exc:
        return f"ERROR: {exc}"

    if not target.exists():
        return f"ERROR: path not found: {path}"
    if not target.is_dir():
        return f"ERROR: not a directory: {path}"

    items = []
    for item in sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
        if item.name == "__pycache__":
            continue
        label = "[DIR]" if item.is_dir() else "[FILE]"
        items.append(f"{label} {item.relative_to(_read_root(area))}")
        if len(items) >= MAX_LIST_ITEMS:
            items.append("[TRUNCATED]")
            break

    return "\n".join(items) if items else "(empty)"


def _read(area: str, path: str) -> str:
    try:
        target = _resolve(_read_root(area), path)
    except ValueError as exc:
        return f"ERROR: {exc}"

    if not target.exists():
        return f"ERROR: file not found: {path}"
    if target.is_dir():
        return f"ERROR: path is a directory: {path}"

    data = target.read_text(encoding="utf-8", errors="replace")
    if len(data) > MAX_READ_CHARS:
        return data[:MAX_READ_CHARS] + "\n\n[TRUNCATED]"
    return data


def _write(path: str, content: str, mode: str, create_dirs: bool) -> str:
    try:
        target = _resolve(PLUGINS_ROOT, path)
        _validate_plugin_write_path(target.relative_to(PLUGINS_ROOT))
    except ValueError as exc:
        return f"ERROR: {exc}"

    normalized_mode = (mode or "").strip().lower()
    if normalized_mode not in VALID_WRITE_MODES:
        return "ERROR: invalid mode. Use create, overwrite, or append."
    if target.exists() and target.is_dir():
        return f"ERROR: path is a directory: {path}"

    parent = target.parent
    if not parent.exists():
        if create_dirs:
            parent.mkdir(parents=True, exist_ok=True)
        else:
            return f"ERROR: parent directory not found: {parent.relative_to(PLUGINS_ROOT)}"
    elif not parent.is_dir():
        return f"ERROR: parent path is not a directory: {parent}"

    try:
        if normalized_mode == "create":
            if target.exists():
                return f"ERROR: file already exists: {path}. Use mode='overwrite' or mode='append'."
            target.write_text(content, encoding="utf-8")
            verb = "created"
        elif normalized_mode == "overwrite":
            if not target.exists():
                return f"ERROR: file not found for overwrite: {path}"
            target.write_text(content, encoding="utf-8")
            verb = "overwrote"
        else:
            if not target.exists():
                return f"ERROR: file not found for append: {path}"
            with target.open("a", encoding="utf-8") as handle:
                handle.write(content)
            verb = "appended"
    except OSError as exc:
        return f"ERROR: write failed: {exc}"

    return f"OK: {verb} {len(content)} chars at {target.relative_to(PLUGINS_ROOT)}"


def _mkdir(path: str, create_dirs: bool) -> str:
    try:
        target = _resolve(PLUGINS_ROOT, path)
        _validate_plugin_dir_path(target.relative_to(PLUGINS_ROOT))
    except ValueError as exc:
        return f"ERROR: {exc}"

    if target.exists():
        if target.is_dir():
            return f"ERROR: directory already exists: {path}"
        return f"ERROR: path exists and is not a directory: {path}"

    parent = target.parent
    if not parent.exists() and not create_dirs:
        return f"ERROR: parent directory not found: {parent.relative_to(PLUGINS_ROOT)}"
    if parent.exists() and not parent.is_dir():
        return f"ERROR: parent path is not a directory: {parent}"

    try:
        target.mkdir(parents=create_dirs, exist_ok=False)
    except OSError as exc:
        return f"ERROR: mkdir failed: {exc}"

    return f"OK: created directory {target.relative_to(PLUGINS_ROOT)}"


def _scaffold(plugin_name: str) -> str:
    name = (plugin_name or "").strip()
    if not VALID_PLUGIN_RE.fullmatch(name):
        return "ERROR: plugin_name must be a valid Python package name using letters, numbers, and underscores."
    if not PLUGIN_TEMPLATE_FILE.exists():
        return f"ERROR: plugin template not found: {PLUGIN_TEMPLATE_FILE}"

    package_dir = PLUGINS_ROOT / name
    init_file = package_dir / "__init__.py"
    if package_dir.exists():
        return f"ERROR: plugin already exists: {name}"
    if name in _existing_tool_names():
        return f"ERROR: tool name already exists: {name}"

    template = PLUGIN_TEMPLATE_FILE.read_text(encoding="utf-8", errors="replace")
    content = (
        template.replace("PLUGIN_NAME", name)
        .replace("PLUGIN_DESCRIPTION", f"{name} plugin description")
    )

    package_dir.mkdir(parents=True, exist_ok=False)
    init_file.write_text(content, encoding="utf-8")
    return f"OK: scaffolded plugin {name} at {init_file.relative_to(PLUGINS_ROOT)}"


def plugin_manager(
    action: str,
    area: str = "plugins",
    path: str = "",
    content: str = "",
    mode: str = "create",
    create_dirs: bool = False,
    plugin_name: str = "",
) -> str:
    """Inspect templates and tools, then manage plugins in the plugins folder."""
    PLUGINS_ROOT.mkdir(parents=True, exist_ok=True)

    normalized_action = (action or "").strip().lower()
    if normalized_action == "list":
        return _list(area=area, path=path)
    if normalized_action == "read":
        if not path:
            return "ERROR: path is required for action='read'."
        return _read(area=area, path=path)
    if normalized_action == "write":
        if area and area.strip().lower() != "plugins":
            return "ERROR: action='write' only supports area='plugins'."
        if not path:
            return "ERROR: path is required for action='write'."
        return _write(path=path, content=content, mode=mode, create_dirs=create_dirs)
    if normalized_action == "mkdir":
        if area and area.strip().lower() != "plugins":
            return "ERROR: action='mkdir' only supports area='plugins'."
        if not path:
            return "ERROR: path is required for action='mkdir'."
        return _mkdir(path=path, create_dirs=create_dirs)
    if normalized_action == "scaffold":
        return _scaffold(plugin_name=plugin_name)

    return "ERROR: invalid action. Use list, read, write, mkdir, or scaffold."
