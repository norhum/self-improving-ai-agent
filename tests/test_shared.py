import pytest

import local_agent.workspace_paths as workspace_paths


def test_safe_resolve_rejects_absolute_path(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace_paths, "WORKSPACE", tmp_path)

    with pytest.raises(ValueError, match="Absolute paths not allowed."):
        workspace_paths.safe_resolve(str(tmp_path / "note.txt"))


def test_safe_resolve_blocks_workspace_escape(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace_paths, "WORKSPACE", tmp_path)

    with pytest.raises(ValueError, match="Path escapes workspace."):
        workspace_paths.safe_resolve("../outside.txt")


def test_safe_resolve_returns_path_inside_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace_paths, "WORKSPACE", tmp_path)

    result = workspace_paths.safe_resolve("notes/todo.md")
    assert result == (tmp_path / "notes" / "todo.md").resolve()
