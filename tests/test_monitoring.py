import pytest
import requests
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

import agent.monitoring_agent as monitoring


@pytest.fixture
def seen(monkeypatch):
    """Fake the services and capture the prompt sent to the model."""

    seen = {}

    def answer(prompt):
        seen["prompt"] = prompt.to_string()
        return AIMessage("diagnosis")

    monkeypatch.setattr(monitoring, "get_llm", lambda: RunnableLambda(answer))
    monkeypatch.setattr(
        monitoring, "search_docs_optional", lambda q: "GUIDE TEXT"
    )
    monkeypatch.setattr(
        monitoring,
        "get_dag_runs",
        lambda dag, limit: {"runs": [
            {"dag_run_id": "r2", "state": "failed"},
            {"dag_run_id": "r1", "state": "success"},
        ]},
    )
    set_task(monkeypatch, try_number=1)
    return seen


def set_task(monkeypatch, try_number):
    monkeypatch.setattr(
        monitoring,
        "get_task_instances",
        lambda dag, run: {"tasks": [
            {"task_id": "t", "state": "failed", "try_number": try_number}
        ]},
    )


def set_logs(monkeypatch, logs):
    monkeypatch.setattr(monitoring, "get_task_logs", lambda *a: logs)


def ask():
    return monitoring.MonitoringAgent().run("dag", "why did it fail?")


def test_failure_before_databricks_is_diagnosed(monkeypatch, seen):
    set_logs(monkeypatch, "ERROR connection refused")
    assert ask()["analysis"] == "diagnosis"
    assert "connection refused" in seen["prompt"]
    assert "No Databricks run ID" in seen["prompt"]
    assert "GUIDE TEXT" in seen["prompt"]
    assert "'r1'" in seen["prompt"]


def test_task_that_never_started_has_no_log_request(monkeypatch, seen):
    set_task(monkeypatch, try_number=0)

    def fail(*args):
        raise AssertionError("logs should not be requested")

    monkeypatch.setattr(monitoring, "get_task_logs", fail)
    assert ask()["analysis"] == "diagnosis"


def test_run_id_is_found_in_the_trimmed_part_of_a_log(monkeypatch, seen):
    set_logs(
        monkeypatch,
        "x" * 50_000 + "Run submitted with run_id: 42" + "y" * 50_000,
    )
    monkeypatch.setattr(
        monitoring,
        "get_run_details",
        lambda run_id: {
            "run_id": run_id, "tasks": [{"task_key": "k", "run_id": 43}]
        },
    )
    monkeypatch.setattr(
        monitoring,
        "get_task_output",
        lambda run_id: {"error": "boom", "error_trace": None},
    )
    result = ask()
    assert result["databricks"][0]["run_details"]["run_id"] == 42
    assert "boom" in seen["prompt"]
    assert len(seen["prompt"]) < 20_000


def test_databricks_error_does_not_stop_the_diagnosis(monkeypatch, seen):
    set_logs(monkeypatch, "Run submitted with run_id: 42")

    def fail(run_id):
        raise requests.ConnectionError()

    monkeypatch.setattr(monitoring, "get_run_details", fail)
    assert ask()["analysis"] == "diagnosis"
    assert "Databricks run 42 could not be read" in seen["prompt"]


def test_dag_without_runs(monkeypatch, seen):
    monkeypatch.setattr(
        monitoring, "get_dag_runs", lambda dag, limit: {"runs": []}
    )
    assert "no runs yet" in ask()["analysis"]


def test_snowflake_status_is_included(monkeypatch, seen):
    set_logs(monkeypatch, "ok")
    monkeypatch.setattr(monitoring, "is_configured", lambda: True)
    monkeypatch.setattr(
        monitoring, "get_snowflake_status", lambda: {"rows": "EMPTY TABLE"}
    )
    ask()
    assert "EMPTY TABLE" in seen["prompt"]


def test_snowflake_error_does_not_stop_the_diagnosis(monkeypatch, seen):
    set_logs(monkeypatch, "ok")
    monkeypatch.setattr(monitoring, "is_configured", lambda: True)

    def fail():
        raise monitoring.SnowflakeError("login failed")

    monkeypatch.setattr(monitoring, "get_snowflake_status", fail)
    assert ask()["analysis"] == "diagnosis"
    assert "Snowflake could not be checked: login failed" in seen["prompt"]
