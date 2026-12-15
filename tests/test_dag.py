from config import PROJECT_ROOT
from tool.airflow_tool import extract_databricks_job_id


def test_assistant_can_read_the_job_id_from_the_dag():
    path = PROJECT_ROOT / "dags" / "employee_etl_pipeline.py"
    source = path.read_text(encoding="utf-8").replace(
        "DATABRICKS_JOB_ID = 0", "DATABRICKS_JOB_ID = 987"
    )
    assert extract_databricks_job_id(source)
