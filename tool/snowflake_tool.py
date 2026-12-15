"""Fixed, read-only checks on the Snowflake employee table.

Only counts, times and load details are returned, never employee rows.
"""

import logging
import re
from contextlib import contextmanager

from config import (
    REQUEST_TIMEOUT,
    SNOWFLAKE,
    SNOWFLAKE_STAGING_TABLE,
    SNOWFLAKE_TABLE
)

logger = logging.getLogger(__name__)

TABLE_HEALTH_SQL = """
SELECT
    COUNT(*) AS TOTAL_ROWS,
    COUNT(EMPLOYEE_ID) - COUNT(DISTINCT EMPLOYEE_ID) AS DUPLICATE_ID_ROWS,
    COUNT_IF(EMPLOYEE_ID IS NULL) AS MISSING_IDS,
    COUNT_IF(NULLIF(TRIM(EMPLOYEE_NAME), '') IS NULL) AS MISSING_NAMES,
    COUNT_IF(NULLIF(TRIM(DEPARTMENT), '') IS NULL) AS MISSING_DEPARTMENTS,
    MAX(LOADED_AT) AS LAST_LOADED_AT,
    DATEDIFF('hour', MAX(LOADED_AT), CURRENT_TIMESTAMP())
        AS HOURS_SINCE_LAST_LOAD
FROM {table}
"""

LOAD_HISTORY_SQL = """
SELECT
    FILE_NAME, LAST_LOAD_TIME, STATUS, ROW_COUNT, ROW_PARSED,
    ERROR_COUNT, FIRST_ERROR_MESSAGE
FROM TABLE({database}.INFORMATION_SCHEMA.COPY_HISTORY(
    TABLE_NAME => '{staging}',
    START_TIME => DATEADD('day', -7, CURRENT_TIMESTAMP())
))
ORDER BY LAST_LOAD_TIME DESC
LIMIT 20
"""

SLOW_QUERIES_SQL = """
SELECT
    QUERY_TEXT, START_TIME, EXECUTION_STATUS, WAREHOUSE_SIZE,
    TOTAL_ELAPSED_TIME / 1000 AS SECONDS, BYTES_SCANNED
FROM TABLE({database}.INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => '{warehouse}',
    END_TIME_RANGE_START => DATEADD('day', -6, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
WHERE CONTAINS(UPPER(QUERY_TEXT), '{table_name}')
  AND USER_NAME <> CURRENT_USER()
ORDER BY TOTAL_ELAPSED_TIME DESC
LIMIT 5
"""


class SnowflakeError(RuntimeError):
    """A Snowflake problem with a message that is safe to show."""


def is_configured() -> bool:

    return all(
        SNOWFLAKE[key] for key in ("account", "user", "private_key_file")
    )


def _name(value: str) -> str:
    """Names go into the SQL text, so allow plain identifiers only."""

    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", value or ""):
        raise SnowflakeError(f"Invalid Snowflake name in .env: {value!r}")

    return value.upper()


def _build(sql: str) -> str:

    database = _name(SNOWFLAKE["database"])
    schema = _name(SNOWFLAKE["schema"])
    table = _name(SNOWFLAKE_TABLE)

    return sql.format(
        database=database,
        table=f"{database}.{schema}.{table}",
        table_name=table,
        staging=f"{database}.{schema}.{_name(SNOWFLAKE_STAGING_TABLE)}",
        warehouse=_name(SNOWFLAKE["warehouse"])
    )


@contextmanager
def connect():

    try:
        import snowflake.connector

        connection = snowflake.connector.connect(
            **SNOWFLAKE,
            authenticator="SNOWFLAKE_JWT",
            login_timeout=REQUEST_TIMEOUT,
            session_parameters={
                "QUERY_TAG": "ai-dataops",
                "STATEMENT_TIMEOUT_IN_SECONDS": 60
            }
        )
    except Exception as error:
        logger.exception("Snowflake connection failed")
        raise SnowflakeError(
            f"Snowflake login failed ({_reason(error)}). Check the account, "
            "user and private key file in .env."
        ) from error

    try:
        yield connection
    finally:
        connection.close()


def _reason(error: Exception) -> str:

    code = getattr(error, "errno", None)

    return f"error {code}" if code else type(error).__name__


def _hide_values(text):
    """Hide quoted values, which can hold personal data."""

    if not text:
        return text

    return re.sub(r"'(?:[^']|'')*'", "'?'", text)[:500]


def _query(connection, sql: str) -> list[dict]:

    cursor = connection.cursor()

    try:
        cursor.execute(_build(sql))
        columns = [column[0] for column in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        cursor.close()

    for row in rows:
        for field in ("QUERY_TEXT", "FIRST_ERROR_MESSAGE"):
            if field in row:
                row[field] = _hide_values(row[field])

    return [
        {key: None if value is None else str(value)
         for key, value in row.items()}
        for row in rows
    ]


def get_snowflake_status(include_queries: bool = False) -> dict:
    """Run the checks. One failed check does not stop the others."""

    checks = {
        "table_health": TABLE_HEALTH_SQL,
        "load_history_last_7_days": LOAD_HISTORY_SQL
    }

    if include_queries:
        checks["slowest_queries_last_6_days"] = SLOW_QUERIES_SQL

    status = {"table": SNOWFLAKE_TABLE}

    with connect() as connection:
        for name, sql in checks.items():
            try:
                status[name] = _query(connection, sql)
            except SnowflakeError:
                raise
            except Exception as error:
                logger.exception("Snowflake check %s failed", name)
                status[name] = f"Check failed ({_reason(error)})"

    return status
