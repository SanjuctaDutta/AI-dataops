"""DAG, job and notebook details used by two of the agents."""

from tool.airflow_tool import (
    extract_databricks_job_id,
    get_dag_details,
    get_dag_source
)
from tool.databricks_tool import get_job_details, parse_job_details
from tool.notebook_tool import export_notebook


def collect_pipeline_context(dag_id: str) -> dict:

    dag_details = get_dag_details(dag_id)
    job_id = extract_databricks_job_id(get_dag_source(dag_id))

    if job_id is None:
        raise ValueError(
            f"No Databricks job ID found in the source of DAG '{dag_id}'. "
            "It must be a number in the DAG file, such as job_id=123."
        )

    job = parse_job_details(get_job_details(job_id))

    paths = dict.fromkeys(
        task["notebook_path"]
        for task in job["tasks"]
        if task.get("notebook_path")
    )

    notebooks = "\n\n".join(
        f"# Notebook: {path}\n{export_notebook(path)}"
        for path in paths
    )

    return {
        "dag": dag_details,
        "job": job,
        "notebook": notebooks or "This job has no notebook tasks."
    }
