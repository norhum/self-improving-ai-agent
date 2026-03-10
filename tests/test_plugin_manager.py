import local_agent.tools.plugin_manager as plugin_tool


def _configure_roots(monkeypatch, tmp_path):
    tools_root = tmp_path / "tools"
    plugins_root = tools_root / "plugins"
    templates_root = tmp_path / "templates" / "tool"
    template_file = templates_root / "plugin_name" / "__init__.py.template"

    plugins_root.mkdir(parents=True)
    (tools_root / "filesystem.py").write_text("# built-in example\n", encoding="utf-8")
    template_file.parent.mkdir(parents=True)
    template_file.write_text(
        "\n".join([
            'NAME = "PLUGIN_NAME"',
            "SCHEMA = {",
            '    "type": "function",',
            '    "function": {"name": NAME, "description": "PLUGIN_DESCRIPTION", "parameters": {"type": "object", "properties": {}}},',
            "}",
            "",
            "def PLUGIN_NAME() -> str:",
            '    return "ok"',
        ]),
        encoding="utf-8",
    )

    monkeypatch.setattr(plugin_tool, "TOOLS_ROOT", tools_root)
    monkeypatch.setattr(plugin_tool, "PLUGINS_ROOT", plugins_root)
    monkeypatch.setattr(plugin_tool, "TEMPLATES_ROOT", templates_root)
    monkeypatch.setattr(plugin_tool, "PLUGIN_TEMPLATE_FILE", template_file)

    return tools_root, plugins_root, templates_root, template_file


def test_plugin_manager_scaffolds_plugin_from_template(tmp_path, monkeypatch):
    _, plugins_root, _, _ = _configure_roots(monkeypatch, tmp_path)

    result = plugin_tool.plugin_manager(action="scaffold", plugin_name="echo_tool")

    plugin_file = plugins_root / "echo_tool" / "__init__.py"
    assert result.replace("\\", "/") == "OK: scaffolded plugin echo_tool at echo_tool/__init__.py"
    assert plugin_file.exists()

    content = plugin_file.read_text(encoding="utf-8")
    assert 'NAME = "echo_tool"' in content
    assert "def echo_tool() -> str:" in content


def test_plugin_manager_lists_and_reads_templates(tmp_path, monkeypatch):
    _, _, templates_root, _ = _configure_roots(monkeypatch, tmp_path)

    listing = plugin_tool.plugin_manager(action="list", area="templates")
    content = plugin_tool.plugin_manager(
        action="read",
        area="templates",
        path="plugin_name/__init__.py.template",
    )

    assert "[DIR] plugin_name" in listing
    assert 'NAME = "PLUGIN_NAME"' in content
    assert templates_root.exists()


def test_plugin_manager_write_is_limited_to_plugins_area(tmp_path, monkeypatch):
    _, plugins_root, _, _ = _configure_roots(monkeypatch, tmp_path)

    write_result = plugin_tool.plugin_manager(
        action="write",
        path="sample/__init__.py",
        content="NAME = 'sample'\n",
        create_dirs=True,
    )
    blocked_result = plugin_tool.plugin_manager(
        action="write",
        area="tools",
        path="bad.py",
        content="print('no')\n",
    )

    assert write_result.replace("\\", "/") == "OK: created 16 chars at sample/__init__.py"
    assert (plugins_root / "sample" / "__init__.py").exists()
    assert blocked_result == "ERROR: action='write' only supports area='plugins'."


def test_plugin_manager_rejects_plugins_root_file_writes(tmp_path, monkeypatch):
    _configure_roots(monkeypatch, tmp_path)

    result = plugin_tool.plugin_manager(
        action="write",
        path="__init__.py",
        content="# bad\n",
        mode="overwrite",
    )

    assert result == "ERROR: Refusing to modify the plugins package root."


def test_plugin_manager_scaffold_rejects_existing_tool_name(tmp_path, monkeypatch):
    _configure_roots(monkeypatch, tmp_path)

    result = plugin_tool.plugin_manager(action="scaffold", plugin_name="filesystem")

    assert result == "ERROR: tool name already exists: filesystem"
