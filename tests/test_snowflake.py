from contextlib import contextmanager

import pytest
from cryptography.hazmat.primitives.serialization import (
    load_pem_private_key
)

import create_snowflake_key
import tool.snowflake_tool as snowflake
from agent.snowflake_agent import SnowflakeAgent
from graph.ask import explain_error


class FakeConnection:
    """Returns rows, or raises, depending on the SQL."""

    def __init__(self, results):
        self.results = results
        self.description = []

    def cursor(self):
        return self

    def close(self):
        pass

    def execute(self, sql):
        result = next(
            value for key, value in self.results.items() if key in sql
        )
        if isinstance(result, Exception):
            raise result
        self.rows = [tuple(row.values()) for row in result]
        self.description = [(key,) for key in result[0]] if result else []

    def fetchall(self):
        return self.rows


def use(monkeypatch, results):

    @contextmanager
    def connect():
        yield FakeConnection(results)

    monkeypatch.setattr(snowflake, "connect", connect)


def test_failed_check_does_not_stop_the_others(monkeypatch):
    use(monkeypatch, {
        "COPY_HISTORY": RuntimeError("secret detail"),
        "TOTAL_ROWS": [{"TOTAL_ROWS": 6}],
    })
    status = snowflake.get_snowflake_status()
    assert status["table_health"] == [{"TOTAL_ROWS": "6"}]
    assert status["load_history_last_7_days"].startswith("Check failed")
    assert "secret detail" not in str(status)


def test_values_in_queries_and_errors_are_hidden(monkeypatch):
    use(monkeypatch, {
        "COPY_HISTORY": [{"FIRST_ERROR_MESSAGE": "Bad value 'Priya'"}],
        "QUERY_HISTORY": [{"QUERY_TEXT": "WHERE NAME = 'O''Brien'"}],
        "TOTAL_ROWS": [],
    })
    status = str(snowflake.get_snowflake_status(include_queries=True))
    assert "Priya" not in status
    assert "Brien" not in status


def test_unsafe_names_are_refused(monkeypatch):
    monkeypatch.setattr(snowflake, "SNOWFLAKE_TABLE", "X; DROP TABLE Y")
    use(monkeypatch, {})
    with pytest.raises(snowflake.SnowflakeError, match="Invalid"):
        snowflake.get_snowflake_status()


def test_login_error_is_readable(monkeypatch):
    monkeypatch.setitem(snowflake.SNOWFLAKE, "private_key_file", "missing.p8")
    monkeypatch.setitem(snowflake.SNOWFLAKE, "account", "a-b")
    monkeypatch.setitem(snowflake.SNOWFLAKE, "user", "u")
    with pytest.raises(snowflake.SnowflakeError) as caught:
        snowflake.get_snowflake_status()
    assert "login failed" in explain_error(caught.value)


def test_agent_explains_missing_setup():
    assert "not set up" in SnowflakeAgent().run("dag", "q")["analysis"]


def test_key_is_created_once(tmp_path, capsys):
    path = tmp_path / "key.p8"
    create_snowflake_key.main(path)
    key = path.read_bytes()
    assert load_pem_private_key(key, password=None).key_size == 2048
    assert "PRIVATE KEY" not in capsys.readouterr().out
    with pytest.raises(SystemExit):
        create_snowflake_key.main(path)
    assert path.read_bytes() == key
