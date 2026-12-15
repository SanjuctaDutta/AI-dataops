import json
import os
import re

import requests

from config import REQUEST_TIMEOUT

AIRFLOW_URL = (os.getenv("AIRFLOW_URL") or "").rstrip("/")
TOKEN = os.getenv("AIRFLOW_TOKEN")

headers = {
    "Authorization": f"Bearer {TOKEN}"
}


def _get(path: str, params: dict | None = None) -> requests.Response:

    response = requests.get(
        f"{AIRFLOW_URL}/api/v2{path}",
        headers=headers,
        params=params,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    return response


def get_dag_details(dag_id: str):

    data = _get(f"/dags/{dag_id}").json()

    return {
        "dag_id": data["dag_id"],
        "status": "paused" if data["is_paused"] else "active",
        "schedule": data["timetable_summary"],
        "location": data["fileloc"],
        "owner": data["owners"]
    }


def get_dag_tasks(dag_id: str):

    data = _get(f"/dags/{dag_id}/tasks").json()

    tasks = [
        {
            "task_id": task.get("task_id"),
            "task_name": task.get("task_display_name"),
            "operator": task.get("operator_name"),
            "owner": task.get("owner"),
            "downstream_tasks": task.get("downstream_task_ids", [])
        }
        for task in data.get("tasks", [])
    ]

    return {
        "dag_id": dag_id,
        "total_tasks": len(tasks),
        "tasks": tasks
    }


def get_dag_source(dag_id: str) -> str:
    """
    Fetch DAG python source code from Airflow.

    Airflow returns either plain text or {"content": "..."}.
    """

    text = _get(f"/dagSources/{dag_id}").text

    try:
        data = json.loads(text)
    except ValueError:
        return text

    if isinstance(data, dict) and data.get("content"):
        return data["content"]

    return text


def extract_databricks_job_id(dag_source: str):
    """
    Extract the Databricks job_id from DAG python code.

    Handles job_id=123, job_id="123", "job_id": 123 and
    job_id=JOB_ID where JOB_ID = 123 is set in the same file.
    Returns None when the value is only known at runtime.
    """

    literal = re.search(
        r"""\bjob_id["']?\s*[=:]\s*["']?(\d+)""",
        dag_source
    )

    if literal:
        return int(literal.group(1))

    for name in re.findall(
        r"""\bjob_id["']?\s*[=:]\s*([A-Za-z_]\w*)""",
        dag_source
    ):

        assigned = re.search(
            rf"""^\s*{name}\s*(?::\s*\w+\s*)?=\s*["']?(\d+)""",
            dag_source,
            re.MULTILINE
        )

        if assigned:
            return int(assigned.group(1))

    return None


def get_dag_runs(dag_id: str, limit: int = 1):
    """
    Fetch the most recent DAG runs, newest first.
    """

    data = _get(
        f"/dags/{dag_id}/dagRuns",
        params={"limit": limit, "order_by": "-start_date"}
    ).json()

    runs = [
        {
            "dag_run_id": run.get("dag_run_id"),
            "state": run.get("state"),
            "logical_date": run.get("logical_date"),
            "start_date": run.get("start_date"),
            "end_date": run.get("end_date")
        }
        for run in data.get("dag_runs", [])
    ]

    return {
        "dag_id": dag_id,
        "total_runs": len(runs),
        "runs": runs
    }


def get_latest_dag_run(dag_id: str):
    """
    Fetch the latest DAG run.
    """

    runs = get_dag_runs(dag_id)["runs"]

    return runs[0] if runs else None


def get_task_instances(dag_id: str, dag_run_id: str):
    """
    Fetch all task instances for a DAG run.
    """

    data = _get(
        f"/dags/{dag_id}/dagRuns/{dag_run_id}/taskInstances"
    ).json()

    tasks = [
        {
            "task_id": task.get("task_id"),
            "state": task.get("state"),
            "try_number": task.get("try_number"),
            "start_date": task.get("start_date"),
            "end_date": task.get("end_date")
        }
        for task in data.get("task_instances", [])
    ]

    return {
        "dag_run_id": dag_run_id,
        "tasks": tasks
    }


def _log_line(entry) -> str:

    if not isinstance(entry, dict):
        return str(entry)

    parts = [
        str(entry[key])
        for key in ("timestamp", "level", "event")
        if entry.get(key)
    ]

    # Python tracebacks arrive in a separate field.
    if entry.get("error_detail"):
        parts.append(json.dumps(entry["error_detail"]))

    return " ".join(parts)


def get_task_logs(
    dag_id: str,
    dag_run_id: str,
    task_id: str,
    try_number: int
) -> str:
    """
    Fetch logs for a task instance as readable text.
    """

    text = _get(
        f"/dags/{dag_id}/dagRuns/{dag_run_id}"
        f"/taskInstances/{task_id}/logs/{try_number}"
    ).text

    try:
        data = json.loads(text)
    except ValueError:
        return text

    content = data.get("content") if isinstance(data, dict) else None

    if isinstance(content, list):
        return "\n".join(_log_line(entry) for entry in content)

    if isinstance(content, str):
        return content

    return text
