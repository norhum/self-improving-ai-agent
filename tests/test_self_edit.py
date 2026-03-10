from pathlib import Path
from types import SimpleNamespace

import local_agent.self_edit as self_edit
import local_agent.settings as settings
from local_agent.tools import repo_change, repo_filesystem


def _set_repo_env(monkeypatch, tmp_path: Path) -> Path:
    repo_root = tmp_path / "repo"
    workspace = repo_root / "workspace"
    repo_root.mkdir()

    monkeypatch.setattr(settings, "PROJECT_ROOT", repo_root)
    monkeypatch.setattr(settings, "WORKSPACE", workspace)
    monkeypatch.setattr(settings, "MEMORY_FILE", workspace / "memory.md")
    monkeypatch.setattr(settings, "SELF_EDIT_STATE_FILE", workspace / "self_edit_state.json")

    return repo_root


def test_repo_filesystem_edit_and_revert_restores_original_content(tmp_path, monkeypatch):
    repo_root = _set_repo_env(monkeypatch, tmp_path)
    target = repo_root / "src" / "example.py"
    target.parent.mkdir(parents=True)
    target.write_text("print('old')\n", encoding="utf-8")

    edit_result = repo_filesystem.repo_filesystem(
        action="edit",
        path="src/example.py",
        old_text="old",
        new_text="new",
    )
    status_result = repo_change.repo_change(action="status")
    revert_result = repo_change.repo_change(action="revert")

    assert edit_result == "OK: edited src/example.py (1 replacement)."
    assert "Pending self-edit snapshot" in status_result
    assert revert_result.startswith("OK: restored pending self-edit snapshot")
    assert target.read_text(encoding="utf-8") == "print('old')\n"


def test_repo_filesystem_write_and_accept_keeps_new_file(tmp_path, monkeypatch):
    repo_root = _set_repo_env(monkeypatch, tmp_path)
    (repo_root / "src").mkdir()

    write_result = repo_filesystem.repo_filesystem(
        action="write",
        path="src/new_tool.py",
        content="VALUE = 1\n",
    )
    accept_result = repo_change.repo_change(action="accept")

    assert write_result.startswith("OK: created")
    assert accept_result == "OK: accepted pending self-edit snapshot."
    assert (repo_root / "src" / "new_tool.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert repo_change.repo_change(action="status") == "No pending self-edit snapshot."


def test_run_checks_reverts_pending_change_on_failure(tmp_path, monkeypatch):
    repo_root = _set_repo_env(monkeypatch, tmp_path)
    target = repo_root / "src" / "example.py"
    target.parent.mkdir(parents=True)
    target.write_text("print('old')\n", encoding="utf-8")

    repo_filesystem.repo_filesystem(
        action="edit",
        path="src/example.py",
        old_text="old",
        new_text="new",
    )

    def fake_run(*_args, **_kwargs):
        return SimpleNamespace(returncode=1, stdout="test failure", stderr="")

    monkeypatch.setattr(self_edit.subprocess, "run", fake_run)

    result = repo_change.repo_change(action="run_checks")

    assert "ERROR: checks failed. Pending self-edit snapshot was reverted." in result
    assert target.read_text(encoding="utf-8") == "print('old')\n"
    assert repo_change.repo_change(action="status") == "No pending self-edit snapshot."


def test_run_checks_reverts_pending_change_on_timeout(tmp_path, monkeypatch):
    repo_root = _set_repo_env(monkeypatch, tmp_path)
    target = repo_root / "src" / "example.py"
    target.parent.mkdir(parents=True)
    target.write_text("print('old')\n", encoding="utf-8")

    repo_filesystem.repo_filesystem(
        action="edit",
        path="src/example.py",
        old_text="old",
        new_text="new",
    )

    def fake_run(*_args, **_kwargs):
        raise self_edit.subprocess.TimeoutExpired(cmd="pytest", timeout=1)

    monkeypatch.setattr(self_edit.subprocess, "run", fake_run)
    monkeypatch.setattr(self_edit, "MAX_CHECK_SECONDS", 1)

    result = repo_change.repo_change(action="run_checks")

    assert "ERROR: checks timed out after 1 seconds." in result
    assert target.read_text(encoding="utf-8") == "print('old')\n"
    assert repo_change.repo_change(action="status") == "No pending self-edit snapshot."


def test_request_restart_flag_can_be_consumed_once(tmp_path, monkeypatch):
    repo_root = _set_repo_env(monkeypatch, tmp_path)
    (repo_root / "src").mkdir()

    repo_filesystem.repo_filesystem(
        action="write",
        path="src/new_tool.py",
        content="VALUE = 1\n",
    )

    def fake_run(*_args, **_kwargs):
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(self_edit.subprocess, "run", fake_run)
    checks_result = repo_change.repo_change(action="run_checks")
    request_result = repo_change.repo_change(action="request_restart")

    assert checks_result.startswith("OK: checks passed.")
    assert request_result.startswith("OK: restart requested.")
    assert self_edit.consume_restart_request() is True
    assert self_edit.consume_restart_request() is False


def test_repo_filesystem_blocks_git_and_workspace_paths(tmp_path, monkeypatch):
    repo_root = _set_repo_env(monkeypatch, tmp_path)
    (repo_root / ".git").mkdir()
    (repo_root / "workspace").mkdir(exist_ok=True)

    git_result = repo_filesystem.repo_filesystem(action="read", path=".git/config")
    workspace_result = repo_filesystem.repo_filesystem(action="read", path="workspace/memory.md")

    assert git_result == "ERROR: Path is blocked: .git"
    assert workspace_result == "ERROR: Path is blocked: workspace"
