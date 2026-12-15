import os

# Set before the project is imported, so tests never use real services.
# load_dotenv does not override variables that already exist.
os.environ["MISTRAL_API_KEY"] = "test"
os.environ["AIRFLOW_URL"] = "http://airflow.test"
os.environ["AIRFLOW_TOKEN"] = "test"
os.environ["DATABRICKS_HOST"] = "http://databricks.test"
os.environ["DATABRICKS_TOKEN"] = "test"
os.environ["SNOWFLAKE_ACCOUNT"] = ""
