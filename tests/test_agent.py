import json
from types import SimpleNamespace

import pytest

from local_agent.core import session
from local_agent.providers import factory, openrouter
from local_agent.tools.registry import build_tool_usage_guide


def _tool_call(name: str, arguments):
    return SimpleNamespace(function=SimpleNamespace(name=name, arguments=arguments))


def test_execute_tool_calls_parses_json_string_arguments(monkeypatch):
    messages = []

    session.execute_tool_calls(
        messages,
        [_tool_call("echo", '{"text":"hi"}')],
        tool_impl={"echo": lambda text: f"OK:{text}"},
    )

    assert messages[1]["role"] == "tool"
    assert messages[1]["tool_name"] == "echo"
    assert messages[1]["content"] == "OK:hi"


def test_execute_tool_calls_reports_invalid_json_arguments(monkeypatch):
    messages = []

    session.execute_tool_calls(
        messages,
        [_tool_call("echo", '{"text":')],
        tool_impl={"echo": lambda text: f"OK:{text}"},
    )

    assert messages[1]["role"] == "tool"
    assert messages[1]["tool_name"] == "echo"
    assert "ERROR running 'echo': invalid JSON arguments" in messages[1]["content"]


def test_execute_tool_calls_rejects_non_object_json_arguments(monkeypatch):
    messages = []

    session.execute_tool_calls(
        messages,
        [_tool_call("echo", '["x"]')],
        tool_impl={"echo": lambda text: f"OK:{text}"},
    )

    assert messages[1]["role"] == "tool"
    assert messages[1]["tool_name"] == "echo"
    assert "ERROR running 'echo': arguments JSON must be an object" in messages[1]["content"]


def test_build_initial_messages_contains_registry_tool_guide():
    messages = session.build_initial_messages()

    assert messages[0]["role"] == "system"
    assert "Special memory file: memory.md" in messages[0]["content"]
    assert "Special memory file content:" in messages[0]["content"]
    assert "Use the filesystem tool to read/write this file for durable memory." in messages[0]["content"]
    assert "You are allowed to inspect and modify this repository when the user asks for code changes." in messages[0]["content"]
    assert "Do not claim you cannot add tools or edit the codebase when repo-edit tools are available." in messages[0]["content"]
    assert "If the user asks for a new tool, create or update the relevant code, registry wiring, tests, and docs when needed." in messages[0]["content"]
    assert "For repository self-edits outside the workspace, use repo_filesystem." in messages[0]["content"]
    assert "repo_change action='run_checks'" in messages[0]["content"]
    assert "Available tools:" in messages[0]["content"]
    assert "filesystem" in messages[0]["content"]
    assert "repo_filesystem" in messages[0]["content"]
    assert "repo_change" in messages[0]["content"]
    assert "plugin_manager" in messages[0]["content"]
    assert "web_search" in messages[0]["content"]


def test_load_memory_text_for_prompt_creates_workspace_and_memory_file(tmp_path, monkeypatch):
    memory_file = tmp_path / "nested-workspace" / "memory.md"
    monkeypatch.setattr(session, "MEMORY_FILE", memory_file)

    assert not memory_file.exists()

    result = session.load_memory_text_for_prompt()

    assert result == "(empty)"
    assert memory_file.parent.exists()
    assert memory_file.exists()
    assert memory_file.read_text(encoding="utf-8") == ""


def test_tool_usage_guide_includes_registered_tools():
    guide = build_tool_usage_guide()

    assert "filesystem" in guide
    assert "web_search" in guide


def test_execute_tool_calls_sets_tool_call_id_when_missing(monkeypatch):
    messages = []

    session.execute_tool_calls(
        messages,
        [_tool_call("echo", {"text": "hello"})],
        tool_impl={"echo": lambda text: f"OK:{text}"},
    )

    assistant_msg = messages[0]
    tool_msg = messages[1]
    tool_call_id = assistant_msg["tool_calls"][0]["id"]

    assert assistant_msg["role"] == "assistant"
    assert tool_call_id.startswith("tool_call_")
    assert tool_msg["role"] == "tool"
    assert tool_msg["tool_call_id"] == tool_call_id


def test_execute_tool_calls_normalizes_non_string_tool_call_id(monkeypatch):
    messages = []
    tool_call = {
        "id": 12345,
        "type": "function",
        "function": {"name": "echo", "arguments": {"text": "hello"}},
    }

    session.execute_tool_calls(
        messages,
        [tool_call],
        tool_impl={"echo": lambda text: f"OK:{text}"},
    )

    assert messages[0]["tool_calls"][0]["id"] == "12345"
    assert messages[1]["tool_call_id"] == "12345"


def test_build_openrouter_messages_formats_assistant_tool_calls():
    messages = [{
        "role": "assistant",
        "tool_calls": [{
            "id": "call_123",
            "type": "function",
            "function": {"name": "filesystem", "arguments": {"action": "list", "path": ""}},
        }],
    }]

    converted = openrouter.build_openrouter_messages(messages)
    tool_call = converted[0]["tool_calls"][0]

    assert converted[0]["role"] == "assistant"
    assert tool_call["id"] == "call_123"
    assert tool_call["function"]["name"] == "filesystem"
    assert json.loads(tool_call["function"]["arguments"]) == {"action": "list", "path": ""}


def test_build_openrouter_messages_wraps_invalid_json_tool_arguments():
    messages = [{
        "role": "assistant",
        "tool_calls": [{
            "id": "call_123",
            "type": "function",
            "function": {"name": "filesystem", "arguments": "{invalid json"},
        }],
    }]

    converted = openrouter.build_openrouter_messages(messages)
    arguments = converted[0]["tool_calls"][0]["function"]["arguments"]

    assert json.loads(arguments) == {"raw": "{invalid json"}


def test_generate_message_uses_openrouter_provider(monkeypatch):
    sentinel = SimpleNamespace(content="ok", tool_calls=None)
    monkeypatch.setattr(factory, "PROVIDER", "openrouter")
    monkeypatch.setattr(factory, "chat_with_openrouter", lambda _: sentinel)

    result = factory.generate_message([{"role": "user", "content": "hi"}])

    assert result is sentinel


def test_get_active_model_name_by_provider(monkeypatch):
    monkeypatch.setattr(factory, "OLLAMA_MODEL", "ollama-x")
    monkeypatch.setattr(factory, "OPENROUTER_MODEL", "openrouter-x")

    monkeypatch.setattr(factory, "PROVIDER", "openrouter")
    assert factory.get_active_model_name() == "openrouter-x"

    monkeypatch.setattr(factory, "PROVIDER", "ollama")
    assert factory.get_active_model_name() == "ollama-x"

    monkeypatch.setattr(factory, "PROVIDER", "unknown")
    assert factory.get_active_model_name() == "(unknown)"


def test_run_agent_turn_rolls_back_partial_turn_on_provider_error():
    messages = [{"role": "system", "content": "s"}]

    def fail(_messages):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        session.run_agent_turn(
            messages,
            "hello",
            generate_message_fn=fail,
            max_history_messages=50,
        )

    assert messages == [{"role": "system", "content": "s"}]


def test_run_agent_turn_appends_stop_message_when_tool_rounds_exceeded():
    messages = [{"role": "system", "content": "s"}]

    def model_with_tool_call(_messages):
        return SimpleNamespace(
            content="",
            tool_calls=[_tool_call("echo", {"text": "hi"})],
        )

    result = session.run_agent_turn(
        messages,
        "hello",
        generate_message_fn=model_with_tool_call,
        max_tool_rounds=0,
        tool_impl={"echo": lambda text: f"OK:{text}"},
        max_history_messages=50,
    )

    assert result == "Stopped: too many tool rounds."
    assert messages[-1] == {"role": "assistant", "content": "Stopped: too many tool rounds."}


def test_run_agent_turn_refreshes_tool_impl_between_tool_rounds(monkeypatch):
    messages = [{"role": "system", "content": "s"}]
    responses = iter([
        SimpleNamespace(content="", tool_calls=[_tool_call("setup", {})]),
        SimpleNamespace(content="", tool_calls=[_tool_call("echo", {"text": "hi"})]),
        SimpleNamespace(content="done", tool_calls=None),
    ])
    impl_requests = []

    def generate_message(_messages):
        return next(responses)

    def load_tool_impl():
        impl_requests.append(1)
        if len(impl_requests) == 1:
            return {"setup": lambda: "OK:setup"}
        return {"echo": lambda text: f"OK:{text}"}

    monkeypatch.setattr(session, "get_tool_impl", load_tool_impl)

    result = session.run_agent_turn(
        messages,
        "hello",
        generate_message_fn=generate_message,
        max_tool_rounds=5,
        max_history_messages=50,
    )

    assert result == "done"
    assert impl_requests == [1, 1]
    assert messages[3]["content"] == "OK:setup"
    assert messages[5]["content"] == "OK:hi"


def test_run_agent_turn_appends_no_answer_message_when_content_stays_empty():
    messages = [{"role": "system", "content": "s"}]

    def empty_model_response(_messages):
        return SimpleNamespace(content="   ", tool_calls=None)

    result = session.run_agent_turn(
        messages,
        "hello",
        generate_message_fn=empty_model_response,
        max_tool_rounds=0,
        max_history_messages=50,
    )

    assert result == "[No answer generated.]"
    assert messages[-1] == {"role": "assistant", "content": "[No answer generated.]"}


def test_trim_message_history_keeps_first_system_and_latest_tail():
    messages = [{"role": "system", "content": "s"}] + [
        {"role": "user", "content": str(i)} for i in range(6)
    ]

    session.trim_message_history(messages, max_messages=4)

    assert messages == [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "3"},
        {"role": "user", "content": "4"},
        {"role": "user", "content": "5"},
    ]
