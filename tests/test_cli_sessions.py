import sys

import pytest


@pytest.mark.parametrize("flags", [[], ["--offline"]])
def test_sessions_on_new_database(tmp_path, monkeypatch, capsys, flags):
    from main import main

    monkeypatch.setenv("KB_DB_PATH", str(tmp_path / "new.db"))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    monkeypatch.setenv("SILICONFLOW_API_KEY", "")
    monkeypatch.setattr(sys, "argv", ["main.py", "sessions", *flags])
    main()
    assert "暂无会话记录" in capsys.readouterr().out
