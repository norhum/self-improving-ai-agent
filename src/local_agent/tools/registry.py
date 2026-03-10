import importlib
import pkgutil
import sys
from types import ModuleType


TOOLS_PACKAGE = __package__ or "local_agent.tools"
PLUGIN_PACKAGE = f"{TOOLS_PACKAGE}.plugins"
PLUGIN_SKIP_NAMES = {"__init__"}
BUILTIN_MODULE_NAMES = (
    "filesystem",
    "plugin_manager",
    "repo_change",
    "repo_filesystem",
    "web_search",
)


def _iter_module_names(package_name: str, *, skip_names: set[str] | None = None) -> list[str]:
    """Return importable child module names for a package in stable order."""
    importlib.invalidate_caches()
    package = importlib.import_module(package_name)
    package_paths = getattr(package, "__path__", None)
    if not package_paths:
        return []

    skip = skip_names or set()
    names = []
    for module_info in pkgutil.iter_modules(package_paths):
        if module_info.name.startswith("_") or module_info.name in skip:
            continue
        names.append(module_info.name)
    return sorted(names)


def _import_tool_module(full_name: str) -> ModuleType:
    """Import or reload a tool module so newly added plugins are picked up."""
    existing = sys.modules.get(full_name)
    if existing is not None:
        return importlib.reload(existing)
    return importlib.import_module(full_name)


def _log_plugin_load_warning(full_name: str, error: Exception) -> None:
    """Log a plugin load failure without breaking the whole application."""
    print(f"Skipping plugin '{full_name}': {error}")


def _load_tool_definition(module: ModuleType) -> tuple[str, dict, callable]:
    """Extract a tool contract from a module or package."""
    module_name = module.__name__
    tool_name = getattr(module, "NAME", None)
    if not isinstance(tool_name, str) or not tool_name.strip():
        raise RuntimeError(f"{module_name} must define a non-empty NAME string")
    tool_name = tool_name.strip()

    schema = getattr(module, "SCHEMA", None)
    if not isinstance(schema, dict):
        raise RuntimeError(f"{module_name} must define SCHEMA as a dict")

    function_schema = schema.get("function") or {}
    schema_name = (function_schema.get("name") or "").strip()
    if schema_name != tool_name:
        raise RuntimeError(
            f"{module_name} has NAME='{tool_name}' but schema function name '{schema_name}'"
        )

    tool_fn = getattr(module, "TOOL_FN", None)
    if tool_fn is None:
        tool_fn = getattr(module, tool_name, None)
    if not callable(tool_fn):
        raise RuntimeError(
            f"{module_name} must define TOOL_FN or a callable named '{tool_name}'"
        )

    return tool_name, schema, tool_fn


def load_tool_registry(
    *,
    package_name: str = TOOLS_PACKAGE,
    plugin_package: str = PLUGIN_PACKAGE,
    built_in_names: tuple[str, ...] = BUILTIN_MODULE_NAMES,
) -> tuple[list[dict], dict[str, callable]]:
    """Load fixed built-in tools plus auto-discovered plugin packages."""
    built_in_module_names = [f"{package_name}.{name}" for name in built_in_names]
    try:
        plugin_module_names = [
            f"{plugin_package}.{name}"
            for name in _iter_module_names(plugin_package, skip_names=PLUGIN_SKIP_NAMES)
        ]
    except ModuleNotFoundError:
        plugin_module_names = []

    tools = []
    tool_impl = {}
    for full_name in built_in_module_names:
        module = _import_tool_module(full_name)
        tool_name, schema, tool_fn = _load_tool_definition(module)
        if tool_name in tool_impl:
            raise RuntimeError(f"Duplicate tool name '{tool_name}' discovered in {full_name}")
        tools.append(schema)
        tool_impl[tool_name] = tool_fn

    for full_name in plugin_module_names:
        try:
            module = _import_tool_module(full_name)
            tool_name, schema, tool_fn = _load_tool_definition(module)
            if tool_name in tool_impl:
                raise RuntimeError(f"duplicate tool name '{tool_name}'")
        except Exception as exc:
            _log_plugin_load_warning(full_name, exc)
            continue
        tools.append(schema)
        tool_impl[tool_name] = tool_fn

    return tools, tool_impl


def get_tools() -> list[dict]:
    """Return the current discovered tool schemas."""
    tools, _ = load_tool_registry()
    return tools


def get_tool_impl() -> dict[str, callable]:
    """Return the current discovered tool implementations."""
    _, tool_impl = load_tool_registry()
    return tool_impl


def build_tool_usage_guide() -> str:
    """Build a plain-text usage summary for all registered tools.

    Expected schema shape (per entry in get_tools()):
    {
      "type": "function",
      "function": {
        "name": "<tool_name>",
        "description": "<tool_description>",
        "parameters": {
          "type": "object",
          "properties": {
            "<param_name>": {"type": "<json_type>", "description": "<param_description>"}
          },
          "required": ["<param_name>"]
        }
      }
    }
    """
    lines = []

    for schema in get_tools():
        fn = schema.get("function") or {}
        name = fn.get("name") or "(unnamed_tool)"
        description = (fn.get("description") or "").strip()
        parameters = fn.get("parameters") or {}
        properties = parameters.get("properties") or {}
        required = set(parameters.get("required") or [])

        if properties:
            param_parts = []
            for param_name, meta in properties.items():
                meta = meta or {}
                label = "required" if param_name in required else "optional"
                param_description = (meta.get("description") or "").strip()
                if param_description:
                    param_parts.append(f"{param_name} ({label}): {param_description}")
                else:
                    param_parts.append(f"{param_name} ({label})")
            lines.append(f"- {name}: {description} Parameters: {'; '.join(param_parts)}")
        else:
            lines.append(f"- {name}: {description}")

    return "\n".join(lines)
