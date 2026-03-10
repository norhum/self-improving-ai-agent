import builtins

from local_agent.transports import cli


def test_run_cli_exits_on_keyboard_interrupt(monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_initial_messages", lambda: [])
    monkeypatch.setattr(cli, "get_active_model_name", lambda: "model-x")
    monkeypatch.setattr(builtins, "input", lambda _: (_ for _ in ()).throw(KeyboardInterrupt()))

    called = {"count": 0}
    monkeypatch.setattr(cli, "run_agent_turn", lambda *_: called.__setitem__("count", called["count"] + 1))

    cli.run_cli()
    out = capsys.readouterr().out

    assert "Exiting." in out
    assert called["count"] == 0


def test_run_cli_skips_empty_input(monkeypatch):
    monkeypatch.setattr(cli, "build_initial_messages", lambda: [])
    monkeypatch.setattr(cli, "get_active_model_name", lambda: "model-x")

    inputs = iter(["", "exit"])
    monkeypatch.setattr(builtins, "input", lambda _: next(inputs))

    called = {"count": 0}
    monkeypatch.setattr(cli, "run_agent_turn", lambda *_: called.__setitem__("count", called["count"] + 1))

    cli.run_cli()

    assert called["count"] == 0


def test_run_cli_prints_agent_response(monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_initial_messages", lambda: [])
    monkeypatch.setattr(cli, "get_active_model_name", lambda: "model-x")

    inputs = iter(["hello", "exit"])
    monkeypatch.setattr(builtins, "input", lambda _: next(inputs))
    monkeypatch.setattr(cli, "run_agent_turn", lambda *_: "hi there")

    cli.run_cli()
    out = capsys.readouterr().out

    assert "Agent> hi there" in out
