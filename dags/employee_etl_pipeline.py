"""Employee ETL: run the Databricks job, then load the result into Snowflake.

Before you copy this file to the Airflow VM, check the settings below.
It needs these packages in Airflow's environment:

    apache-airflow-providers-databricks
    apache-airflow-providers-snowflake   (only if LOAD_SNOWFLAKE is True)
"""

from datetime import datetime, timedelta

from airflow.providers.databricks.operators.databricks import (
    DatabricksRunNowOperator
)
from airflow.sdk import DAG

# Replace 0 with your job's ID, from the job's page in Databricks.
# Keep it as a plain number here: the assistant reads it from this file.
DATABRICKS_JOB_ID = 0

# Change to True after you finish Part 2 of SNOWFLAKE.md.
LOAD_SNOWFLAKE = False

if not DATABRICKS_JOB_ID:
    raise ValueError("Set DATABRICKS_JOB_ID in employee_etl_pipeline.py")


with DAG(
    dag_id="employee_etl_pipeline",
    description="Employee data: Databricks, ADLS Gen2 and Snowflake",
    schedule="@daily",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    # Two loads at once could overwrite each other's staging data.
    max_active_runs=1,
    default_args={
        "owner": "data-engineering",
        "retries": 1,
        "retry_delay": timedelta(minutes=5),
    },
    tags=["employee", "databricks", "snowflake"],
) as dag:

    # Waits for the job to finish, and fails if the job fails.
    run_databricks_employee_job = DatabricksRunNowOperator(
        task_id="run_databricks_employee_job",
        databricks_conn_id="databricks_default",
        job_id=DATABRICKS_JOB_ID,
        execution_timeout=timedelta(hours=2),
    )

    if LOAD_SNOWFLAKE:
        from airflow.providers.common.sql.operators.sql import (
            SQLExecuteQueryOperator
        )

        # Fails, and keeps the previous data, if there are no rows to load.
        load_snowflake = SQLExecuteQueryOperator(
            task_id="load_snowflake",
            conn_id="snowflake_default",
            sql="CALL DATAOPS.HR.LOAD_EMPLOYEES()",
            execution_timeout=timedelta(minutes=30),
        )

        run_databricks_employee_job >> load_snowflake
