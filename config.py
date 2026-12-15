"""Settings and helpers shared by every module."""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent

load_dotenv(PROJECT_ROOT / ".env")

DAG_ID = os.getenv("DAG_ID", "employee_etl_pipeline")
MISTRAL_MODEL = os.getenv("MISTRAL_MODEL", "mistral-large-latest")

CHROMA_DIR = str(PROJECT_ROOT / "chroma_db")
DOCS_DIR = PROJECT_ROOT / "docs"

REQUEST_TIMEOUT = 30

# Log text sent to the model, per task. Errors are normally at the end.
MAX_LOG_CHARS = 8000

# How many past runs the monitoring agent can see.
RUN_HISTORY_LIMIT = 30


def get_llm():
    from langchain_mistralai import ChatMistralAI

    return ChatMistralAI(
        model=MISTRAL_MODEL,
        temperature=0,
        api_key=os.getenv("MISTRAL_API_KEY"),
    )


def trim_text(text, limit: int = MAX_LOG_CHARS) -> str:
    """Keep the start and (mostly) the end of long text."""

    text = text or ""

    if len(text) <= limit:
        return text

    head = limit // 4
    tail = limit - head
    dropped = len(text) - limit

    return f"{text[:head]}\n... [{dropped} characters removed] ...\n{text[-tail:]}"


# Snowflake is optional. It is used once account, user and key are all set.
SNOWFLAKE = {
    "account": os.getenv("SNOWFLAKE_ACCOUNT"),
    "user": os.getenv("SNOWFLAKE_USER"),
    "private_key_file": os.path.expanduser(
        os.getenv("SNOWFLAKE_PRIVATE_KEY_FILE") or ""
    ),
    "role": os.getenv("SNOWFLAKE_ROLE", "DATAOPS_READER"),
    "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "DATAOPS_WH"),
    "database": os.getenv("SNOWFLAKE_DATABASE", "DATAOPS"),
    "schema": os.getenv("SNOWFLAKE_SCHEMA", "HR"),
}
SNOWFLAKE_TABLE = os.getenv("SNOWFLAKE_TABLE", "EMPLOYEES")
SNOWFLAKE_STAGING_TABLE = os.getenv(
    "SNOWFLAKE_STAGING_TABLE", "EMPLOYEES_STAGING"
)
