import os

import local_agent.settings as settings


def test_load_env_file_sets_missing_values(tmp_path, monkeypatch):
    env_file = tmp_path / ".env.bot"
    env_file.write_text("TEST_SETTING_ALPHA=one\n", encoding="utf-8")
    monkeypatch.delenv("TEST_SETTING_ALPHA", raising=False)

    settings._load_env_file(env_file)

    assert os.getenv("TEST_SETTING_ALPHA") == "one"


def test_load_env_file_does_not_override_existing_env(tmp_path, monkeypatch):
    env_file = tmp_path / ".env.bot"
    env_file.write_text("TEST_SETTING_BETA=from_file\n", encoding="utf-8")
    monkeypatch.setenv("TEST_SETTING_BETA", "from_process")

    settings._load_env_file(env_file)

    assert os.getenv("TEST_SETTING_BETA") == "from_process"


def test_load_env_file_parses_export_quotes_and_comments(tmp_path, monkeypatch):
    env_file = tmp_path / ".env.bot"
    env_file.write_text(
        "\n".join([
            "# comment line",
            "export TEST_SETTING_GAMMA='hello world'",
            'TEST_SETTING_DELTA="quoted value"',
            "TEST_SETTING_EPSILON=plain value # inline comment",
        ])
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("TEST_SETTING_GAMMA", raising=False)
    monkeypatch.delenv("TEST_SETTING_DELTA", raising=False)
    monkeypatch.delenv("TEST_SETTING_EPSILON", raising=False)

    settings._load_env_file(env_file)

    assert os.getenv("TEST_SETTING_GAMMA") == "hello world"
    assert os.getenv("TEST_SETTING_DELTA") == "quoted value"
    assert os.getenv("TEST_SETTING_EPSILON") == "plain value"
