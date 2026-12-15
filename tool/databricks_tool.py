import os

import requests

from config import REQUEST_TIMEOUT

DATABRICKS_HOST = (os.getenv("DATABRICKS_HOST") or "").rstrip("/")
DATABRICKS_TOKEN = os.getenv("DATABRICKS_TOKEN")

headers = {
    "Authorization": f"Bearer {DATABRICKS_TOKEN}"
}

# Only these cluster fields are sent to the model. Spark config, environment
# variables and init scripts are left out because they can contain secrets.
CLUSTER_FIELDS = (
    "spark_version",
    "node_type_id",
    "driver_node_type_id",
    "num_workers",
    "autoscale",
    "runtime_engine",
    "data_security_mode"
)


def _get(path: str, params: dict) -> dict:

    response = requests.get(
        f"{DATABRICKS_HOST}{path}",
        headers=headers,
        params=params,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    return response.json()


# --------------------------------------------------
# JOB DETAILS
# --------------------------------------------------

def get_job_details(job_id: int):

    return _get("/api/2.2/jobs/get", {"job_id": job_id})


def _cluster_summary(cluster: dict) -> dict:

    return {
        field: cluster[field]
        for field in CLUSTER_FIELDS
        if field in cluster
    }


def _task_compute(task: dict, job_clusters: dict):

    if "new_cluster" in task:
        return _cluster_summary(task["new_cluster"])

    if "job_cluster_key" in task:
        return job_clusters.get(task["job_cluster_key"])

    if "existing_cluster_id" in task:
        return {"existing_cluster_id": task["existing_cluster_id"]}

    return "Not specified in the job (usually serverless)"


def parse_job_details(job_data: dict):

    settings = job_data.get("settings", {})

    job_clusters = {
        cluster.get("job_cluster_key"): _cluster_summary(
            cluster.get("new_cluster", {})
        )
        for cluster in settings.get("job_clusters", [])
    }

    tasks = []

    for task in settings.get("tasks", []):

        task_info = {
            "task_key": task.get("task_key"),
            "depends_on": [
                dep.get("task_key")
                for dep in task.get("depends_on", [])
            ],
            "compute": _task_compute(task, job_clusters),
            "max_retries": task.get("max_retries", 0),
            "timeout_seconds": task.get("timeout_seconds", 0)
        }

        if "notebook_task" in task:
            task_info["type"] = "Notebook"
            task_info["notebook_path"] = (
                task["notebook_task"].get("notebook_path")
            )

        elif "spark_python_task" in task:
            task_info["type"] = "PySpark"

        elif "python_wheel_task" in task:
            task_info["type"] = "Python Wheel"

        else:
            task_info["type"] = "Unknown"

        tasks.append(task_info)

    return {
        "job_id": job_data.get("job_id"),
        "job_name": settings.get("name"),
        "max_concurrent_runs": settings.get("max_concurrent_runs"),
        "tasks": tasks
    }


# --------------------------------------------------
# RUN DETAILS
# --------------------------------------------------

def get_run_details(run_id: int):

    data = _get("/api/2.2/jobs/runs/get", {"run_id": run_id})

    return {
        "run_id": data.get("run_id"),
        "job_id": data.get("job_id"),
        "run_name": data.get("run_name"),
        "state": data.get("state"),
        "tasks": [
            {
                "task_key": task.get("task_key"),
                "run_id": task.get("run_id"),
                "state": task.get("state"),
                "attempt_number": task.get("attempt_number"),
                "start_time": task.get("start_time"),
                "end_time": task.get("end_time")
            }
            for task in data.get("tasks", [])
        ]
    }


# --------------------------------------------------
# TASK OUTPUT
# --------------------------------------------------

def get_task_output(task_run_id: int):

    data = _get("/api/2.1/jobs/runs/get-output", {"run_id": task_run_id})

    return {
        "task_run_id": task_run_id,
        "notebook_output": data.get("notebook_output"),
        "error": data.get("error"),
        "error_trace": data.get("error_trace")
    }
