import errno

import local_agent.tools.filesystem as filesystem_tool
import local_agent.workspace_paths as workspace_paths


def _set_workspace(monkeypatch, path):
    monkeypatch.setattr(workspace_paths, "WORKSPACE", path)


def test_list_files_empty_dir(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)

    result = filesystem_tool.filesystem(action="list")
    assert result == "(empty)"


def test_list_files_includes_dir_and_file(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")

    result = filesystem_tool.filesystem(action="list")
    assert "[DIR] docs" in result
    assert "[FILE] notes.txt" in result


def test_read_file_missing_returns_error(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)

    result = filesystem_tool.filesystem(action="read", path="missing.txt")
    assert result.startswith("ERROR: file not found")


def test_read_file_truncates_large_content(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    (tmp_path / "big.txt").write_text("x" * 21000, encoding="utf-8")

    result = filesystem_tool.filesystem(action="read", path="big.txt")
    assert result.endswith("[TRUNCATED]")


def test_write_file_creates_file_and_dirs(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)

    result = filesystem_tool.filesystem(
        action="write",
        path="notes/todo.txt",
        content="buy milk",
        create_dirs=True,
    )

    assert result.startswith("OK: created")
    assert (tmp_path / "notes" / "todo.txt").read_text(encoding="utf-8") == "buy milk"


def test_write_file_requires_explicit_overwrite_mode(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    (tmp_path / "note.txt").write_text("old", encoding="utf-8")

    result = filesystem_tool.filesystem(action="write", path="note.txt", content="new")

    assert result.startswith("ERROR: file already exists")
    assert (tmp_path / "note.txt").read_text(encoding="utf-8") == "old"


def test_write_file_supports_overwrite_and_append(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    (tmp_path / "note.txt").write_text("old", encoding="utf-8")

    overwrite_result = filesystem_tool.filesystem(
        action="write",
        path="note.txt",
        content="new",
        mode="overwrite",
    )
    append_result = filesystem_tool.filesystem(
        action="write",
        path="note.txt",
        content="!",
        mode="append",
    )

    assert overwrite_result.startswith("OK: overwrote")
    assert append_result.startswith("OK: appended")
    assert (tmp_path / "note.txt").read_text(encoding="utf-8") == "new!"


def test_file_tools_work_with_non_txt_extensions(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)

    write_py = filesystem_tool.filesystem(
        action="write",
        path="code/tool.py",
        content="print('hi')\n",
        create_dirs=True,
    )
    write_json = filesystem_tool.filesystem(
        action="write",
        path="config/app.json",
        content='{"name":"demo"}\n',
        create_dirs=True,
    )
    edit_py = filesystem_tool.filesystem(
        action="edit",
        path="code/tool.py",
        old_text="hi",
        new_text="hello",
    )
    read_py = filesystem_tool.filesystem(action="read", path="code/tool.py")
    delete_json = filesystem_tool.filesystem(action="delete", path="config/app.json")

    assert write_py.startswith("OK: created")
    assert write_json.startswith("OK: created")
    assert edit_py.endswith("(1 replacement).")
    assert "tool.py" in edit_py
    assert "print('hello')" in read_py
    assert delete_json.startswith("OK: deleted file")
    assert "app.json" in delete_json
    assert not (tmp_path / "config" / "app.json").exists()


def test_edit_file_replaces_one_or_all(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    (tmp_path / "doc.txt").write_text("alpha beta alpha", encoding="utf-8")

    one_result = filesystem_tool.filesystem(
        action="edit",
        path="doc.txt",
        old_text="beta",
        new_text="BETA",
    )
    all_result = filesystem_tool.filesystem(
        action="edit",
        path="doc.txt",
        old_text="alpha",
        new_text="ALPHA",
        replace_all=True,
    )

    assert one_result == "OK: edited doc.txt (1 replacement)."
    assert all_result == "OK: edited doc.txt (2 replacements)."
    assert (tmp_path / "doc.txt").read_text(encoding="utf-8") == "ALPHA BETA ALPHA"


def test_edit_file_blocks_ambiguous_single_replace(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    (tmp_path / "doc.txt").write_text("x y x", encoding="utf-8")

    result = filesystem_tool.filesystem(action="edit", path="doc.txt", old_text="x", new_text="z")

    assert "matched 2 locations" in result


def test_delete_path_file_and_recursive_directory(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    (tmp_path / "note.txt").write_text("data", encoding="utf-8")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "app.log").write_text("line", encoding="utf-8")

    file_result = filesystem_tool.filesystem(action="delete", path="note.txt")
    non_recursive_result = filesystem_tool.filesystem(action="delete", path="logs")
    recursive_result = filesystem_tool.filesystem(action="delete", path="logs", recursive=True)

    assert file_result == "OK: deleted file note.txt"
    assert non_recursive_result.startswith("ERROR: directory not empty")
    assert recursive_result == "OK: deleted directory logs"
    assert not (tmp_path / "note.txt").exists()
    assert not (tmp_path / "logs").exists()


def test_delete_path_blocks_workspace_root_and_handles_missing_ok(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)

    root_result = filesystem_tool.filesystem(action="delete", path=".")
    missing_result = filesystem_tool.filesystem(action="delete", path="missing.txt", missing_ok=True)

    assert root_result == "ERROR: refusing to delete workspace root."
    assert missing_result == "OK: already missing: missing.txt"


def test_delete_path_allows_memory_file(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    memory_file = tmp_path / "memory.md"
    memory_file.write_text("# Memory\n\n- note\n", encoding="utf-8")

    result = filesystem_tool.filesystem(action="delete", path="memory.md")

    assert result == "OK: deleted file memory.md"
    assert not memory_file.exists()


def test_mkdir_and_move_actions(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)

    mkdir_result = filesystem_tool.filesystem(
        action="mkdir",
        path="logs/app",
        create_dirs=True,
    )
    write_result = filesystem_tool.filesystem(
        action="write",
        path="logs/app/run.log",
        content="line1",
    )
    move_result = filesystem_tool.filesystem(
        action="move",
        path="logs/app/run.log",
        to_path="archive/run.log",
        create_dirs=True,
    )

    assert mkdir_result.startswith("OK: created directory ")
    assert mkdir_result.replace("\\", "/").endswith("logs/app")
    assert write_result.startswith("OK: created")
    assert move_result.startswith("OK: moved ")
    assert move_result.replace("\\", "/").endswith("logs/app/run.log -> archive/run.log")
    assert (tmp_path / "archive" / "run.log").read_text(encoding="utf-8") == "line1"


def test_move_falls_back_to_shutil_move_on_cross_device_error(tmp_path, monkeypatch):
    _set_workspace(monkeypatch, tmp_path)
    (tmp_path / "from.txt").write_text("hello", encoding="utf-8")

    path_cls = type(tmp_path / "x")

    def fail_rename(self, target):
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    move_calls = []
    original_move = filesystem_tool.shutil.move

    def tracked_move(src, dst):
        move_calls.append((src, dst))
        return original_move(src, dst)

    monkeypatch.setattr(path_cls, "rename", fail_rename, raising=True)
    monkeypatch.setattr(filesystem_tool.shutil, "move", tracked_move)

    result = filesystem_tool.filesystem(
        action="move",
        path="from.txt",
        to_path="nested/to.txt",
        create_dirs=True,
    )

    assert result.startswith("OK: moved ")
    assert result.replace("\\", "/").endswith("from.txt -> nested/to.txt")
    assert move_calls
    assert not (tmp_path / "from.txt").exists()
    assert (tmp_path / "nested" / "to.txt").read_text(encoding="utf-8") == "hello"
