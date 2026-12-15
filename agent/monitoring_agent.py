import re

import requests

from config import RUN_HISTORY_LIMIT, get_llm, trim_text
from prompts.prompt import MONITORING_ANALYSIS_PROMPT
from rag.retriever import search_docs_optional
from tool.airflow_tool import get_dag_runs, get_task_instances, get_task_logs
from tool.databricks_tool import get_run_details, get_task_output
from tool.snowflake_tool import (
    SnowflakeError,
    get_snowflake_status,
    is_configured
)


class MonitoringAgent:

    def run(self, dag_id: str, question: str):

        history = get_dag_runs(dag_id, limit=RUN_HISTORY_LIMIT)["runs"]

        if not history:
            return {
                "analysis": f"DAG '{dag_id}' has no runs yet.",
                "airflow": [],
                "databricks": []
            }

        latest_run = history[0]

        # Anything that could not be collected is noted for the model,
        # so one missing piece never stops the diagnosis.
        notes = []

        airflow_logs, databricks_run_ids = self.collect_airflow(
            dag_id, latest_run["dag_run_id"], notes
        )

        if not databricks_run_ids:
            notes.append(
                "No Databricks run ID in the Airflow logs. The run may have "
                "failed, or still be waiting, before the job was submitted."
            )

        databricks_runs = [
            self.collect_databricks(run_id, notes)
            for run_id in databricks_run_ids
        ]

        snowflake = self.collect_snowflake(notes)

        chain = MONITORING_ANALYSIS_PROMPT | get_llm()

        response = chain.invoke(
            {
                "question": question,
                "airflow": {"dag_run": latest_run, "tasks": airflow_logs},
                "databricks": databricks_runs or "Not available",
                "snowflake": snowflake,
                "history": history,
                "notes": "\n".join(notes) or "None",
                "documentation": search_docs_optional(question)
            }
        )

        return {
            "analysis": response.content,
            "airflow": airflow_logs,
            "databricks": databricks_runs,
            "snowflake": snowflake
        }

    def collect_airflow(self, dag_id, dag_run_id, notes):

        airflow_logs = []
        run_ids = []

        for task in get_task_instances(dag_id, dag_run_id)["tasks"]:

            task_id = task["task_id"]
            logs = ""

            # try_number is 0 or empty when the task never started.
            if task["try_number"]:
                try:
                    logs = get_task_logs(
                        dag_id, dag_run_id, task_id, task["try_number"]
                    )
                except requests.RequestException as error:
                    notes.append(
                        f"Logs for task '{task_id}' could not be read: "
                        f"{describe(error)}"
                    )

            # Search the full log before it is trimmed.
            run_id = self.extract_databricks_run_id(logs)

            if run_id and run_id not in run_ids:
                run_ids.append(run_id)

            airflow_logs.append({**task, "logs": trim_text(logs)})

        return airflow_logs, run_ids

    def collect_databricks(self, run_id, notes):

        try:
            details = get_run_details(run_id)
        except requests.RequestException as error:
            notes.append(
                f"Databricks run {run_id} could not be read: "
                f"{describe(error)}"
            )
            return {"run_id": run_id}

        outputs = []

        for task in details["tasks"]:
            try:
                output = get_task_output(task["run_id"])
            except requests.RequestException as error:
                notes.append(
                    f"Output of Databricks task '{task['task_key']}' could "
                    f"not be read: {describe(error)}"
                )
                continue

            output["error_trace"] = trim_text(output["error_trace"])
            outputs.append(output)

        return {"run_details": details, "outputs": outputs}

    @staticmethod
    def collect_snowflake(notes):

        if not is_configured():
            return "Not set up"

        try:
            return get_snowflake_status()
        except SnowflakeError as error:
            notes.append(f"Snowflake could not be checked: {error}")
            return "Not available"

    @staticmethod
    def extract_databricks_run_id(logs: str):

        match = re.search(r"Run submitted with run_id:\s*(\d+)", logs)

        return int(match.group(1)) if match else None


def describe(error: requests.RequestException) -> str:
    """Short reason, without the URL."""

    if error.response is not None:
        return f"HTTP {error.response.status_code}"

    return type(error).__name__
