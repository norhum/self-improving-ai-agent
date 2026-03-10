from local_agent.tools.registry import build_tool_usage_guide, get_tool_impl, get_tools, load_tool_registry


def _tool_name(schema: dict) -> str:
    """Extract the tool name from a function tool schema."""
    return schema["function"]["name"]


def test_registry_schemas_and_impl_are_consistent():
    """Ensure every declared tool schema has exactly one implementation and vice versa."""
    schema_names = [_tool_name(schema) for schema in get_tools()]
    impl_names = list(get_tool_impl().keys())

    assert len(schema_names) == len(set(schema_names)), "Duplicate tool schema names found."
    assert set(schema_names) == set(impl_names), "Tool schemas and implementations are out of sync."


def test_tool_usage_guide_mentions_all_registered_tools():
    """Ensure the generated tool guide includes every registered tool name."""
    guide = build_tool_usage_guide()
    for schema in get_tools():
        name = _tool_name(schema)
        assert name in guide


def test_load_tool_registry_discovers_plugin_packages(tmp_path, monkeypatch):
    package_name = "dummy_tools_discovery"
    package_root = tmp_path / package_name
    plugin_root = package_root / "plugins"
    plugin_package = plugin_root / "echo_plugin"

    package_root.mkdir()
    plugin_root.mkdir()
    plugin_package.mkdir()

    (package_root / "__init__.py").write_text("", encoding="utf-8")
    (plugin_root / "__init__.py").write_text("", encoding="utf-8")
    (package_root / "alpha.py").write_text(
        "\n".join([
            'NAME = "alpha"',
            "SCHEMA = {",
            '    "type": "function",',
            '    "function": {"name": NAME, "description": "Alpha tool", "parameters": {"type": "object", "properties": {}}},',
            "}",
            "",
            "def alpha() -> str:",
            '    return "alpha"',
        ]),
        encoding="utf-8",
    )
    (plugin_package / "__init__.py").write_text(
        "\n".join([
            'NAME = "echo_plugin"',
            "SCHEMA = {",
            '    "type": "function",',
            '    "function": {"name": NAME, "description": "Echo plugin", "parameters": {"type": "object", "properties": {}}},',
            "}",
            "",
            "def echo_plugin() -> str:",
            '    return "echo"',
        ]),
        encoding="utf-8",
    )

    monkeypatch.syspath_prepend(str(tmp_path))

    tools, tool_impl = load_tool_registry(
        package_name=package_name,
        plugin_package=f"{package_name}.plugins",
        built_in_names=("alpha",),
    )

    schema_names = {_tool_name(schema) for schema in tools}

    assert schema_names == {"alpha", "echo_plugin"}
    assert set(tool_impl) == {"alpha", "echo_plugin"}


def test_load_tool_registry_skips_broken_or_duplicate_plugins(tmp_path, monkeypatch, capsys):
    package_name = "dummy_tools_resilience"
    package_root = tmp_path / package_name
    plugin_root = package_root / "plugins"
    plugin_good = plugin_root / "good_plugin"
    plugin_dup = plugin_root / "dup_plugin"
    plugin_bad = plugin_root / "bad_plugin"

    package_root.mkdir()
    plugin_root.mkdir()
    plugin_good.mkdir()
    plugin_dup.mkdir()
    plugin_bad.mkdir()

    (package_root / "__init__.py").write_text("", encoding="utf-8")
    (plugin_root / "__init__.py").write_text("", encoding="utf-8")
    (package_root / "alpha.py").write_text(
        "\n".join([
            'NAME = "alpha"',
            "SCHEMA = {",
            '    "type": "function",',
            '    "function": {"name": NAME, "description": "Alpha tool", "parameters": {"type": "object", "properties": {}}},',
            "}",
            "",
            "def alpha() -> str:",
            '    return "alpha"',
        ]),
        encoding="utf-8",
    )
    (plugin_good / "__init__.py").write_text(
        "\n".join([
            'NAME = "good_plugin"',
            "SCHEMA = {",
            '    "type": "function",',
            '    "function": {"name": NAME, "description": "Good plugin", "parameters": {"type": "object", "properties": {}}},',
            "}",
            "",
            "def good_plugin() -> str:",
            '    return "good"',
        ]),
        encoding="utf-8",
    )
    (plugin_dup / "__init__.py").write_text(
        "\n".join([
            'NAME = "alpha"',
            "SCHEMA = {",
            '    "type": "function",',
            '    "function": {"name": NAME, "description": "Duplicate plugin", "parameters": {"type": "object", "properties": {}}},',
            "}",
            "",
            "def alpha() -> str:",
            '    return "duplicate"',
        ]),
        encoding="utf-8",
    )
    (plugin_bad / "__init__.py").write_text("def broken(:\n", encoding="utf-8")

    monkeypatch.syspath_prepend(str(tmp_path))

    tools, tool_impl = load_tool_registry(
        package_name=package_name,
        plugin_package=f"{package_name}.plugins",
        built_in_names=("alpha",),
    )

    output = capsys.readouterr().out
    schema_names = {_tool_name(schema) for schema in tools}

    assert schema_names == {"alpha", "good_plugin"}
    assert set(tool_impl) == {"alpha", "good_plugin"}
    assert f"Skipping plugin '{package_name}.plugins.bad_plugin'" in output
    assert f"Skipping plugin '{package_name}.plugins.dup_plugin'" in output


def test_load_tool_registry_ignores_stray_top_level_modules_when_not_declared(tmp_path, monkeypatch):
    package_name = "dummy_tools_fixed_builtins"
    package_root = tmp_path / package_name
    plugin_root = package_root / "plugins"
    plugin_good = plugin_root / "good_plugin"

    package_root.mkdir()
    plugin_root.mkdir()
    plugin_good.mkdir()

    (package_root / "__init__.py").write_text("", encoding="utf-8")
    (plugin_root / "__init__.py").write_text("", encoding="utf-8")
    (package_root / "alpha.py").write_text(
        "\n".join([
            'NAME = "alpha"',
            "SCHEMA = {",
            '    "type": "function",',
            '    "function": {"name": NAME, "description": "Alpha tool", "parameters": {"type": "object", "properties": {}}},',
            "}",
            "",
            "def alpha() -> str:",
            '    return "alpha"',
        ]),
        encoding="utf-8",
    )
    (package_root / "tell_time.py").write_text("x = 1\n", encoding="utf-8")
    (plugin_good / "__init__.py").write_text(
        "\n".join([
            'NAME = "good_plugin"',
            "SCHEMA = {",
            '    "type": "function",',
            '    "function": {"name": NAME, "description": "Good plugin", "parameters": {"type": "object", "properties": {}}},',
            "}",
            "",
            "def good_plugin() -> str:",
            '    return "good"',
        ]),
        encoding="utf-8",
    )

    monkeypatch.syspath_prepend(str(tmp_path))

    tools, tool_impl = load_tool_registry(
        package_name=package_name,
        plugin_package=f"{package_name}.plugins",
        built_in_names=("alpha",),
    )

    schema_names = {_tool_name(schema) for schema in tools}

    assert schema_names == {"alpha", "good_plugin"}
    assert set(tool_impl) == {"alpha", "good_plugin"}
