import json
from types import SimpleNamespace

import pytest
import requests

import tool.airflow_tool as airflow
from config import trim_text
from graph.ask import explain_error
from tool.databricks_tool import parse_job_details


@pytest.mark.parametrize("source, expected", [
    ("job_id=123", 123),
    ('job_id="123"', 123),
    ("'job_id': 123", 123),
    ("JOB_ID = 123\nop(job_id=JOB_ID)", 123),
    ('JOB_ID: int = 123\nop(job_id=JOB_ID)', 123),
    ('JOB = Variable.get("x")\nop(job_id=JOB)', None),
    ("no job here", None),
])
def test_job_id(source, expected):
    assert airflow.extract_databricks_job_id(source) == expected


def test_airflow_json_logs_become_text(monkeypatch):
    body = {"content": [
        {"event": "start", "level": "info"},
        {"event": "failed", "level": "error",
         "error_detail": [{"exc_type": "KeyError"}]},
    ]}
    monkeypatch.setattr(
        airflow, "_get", lambda path: SimpleNamespace(text=json.dumps(body))
    )
    logs = airflow.get_task_logs("d", "r", "t", 1)
    assert logs.splitlines()[0] == "info start"
    assert "KeyError" in logs


def test_compute_is_kept_without_secrets():
    job = parse_job_details({"settings": {
        "job_clusters": [{"job_cluster_key": "main", "new_cluster": {
            "num_workers": 8,
            "spark_env_vars": {"PASSWORD": "hunter2"},
        }}],
        "tasks": [{
            "task_key": "a",
            "job_cluster_key": "main",
            "notebook_task": {"notebook_path": "/n"},
        }],
    }})
    assert job["tasks"][0]["compute"] == {"num_workers": 8}
    assert "hunter2" not in str(job)


def test_trim_keeps_the_end():
    text = trim_text("a" * 10_000 + "ERROR", 100)
    assert text.endswith("ERROR")
    assert len(text) < 200


@pytest.mark.parametrize("url, service", [
    ("http://airflow.test/api/v2/dags/run_databricks", "Airflow"),
    ("http://databricks.test/api/2.2/jobs/get", "Databricks"),
])
def test_expired_token_message(url, service):
    response = requests.Response()
    response.status_code = 401
    response.url = url
    message = explain_error(requests.HTTPError(response=response))
    assert message.startswith(service)
    assert "expired" in message
