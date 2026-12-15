"""One entry point for the terminal and Chainlit apps."""

import logging

import httpx
import requests

from config import DAG_ID
from graph.workflow import app
from tool.databricks_tool import DATABRICKS_HOST
from tool.snowflake_tool import SnowflakeError

logger = logging.getLogger(__name__)


def ask(question: str, dag_id: str = DAG_ID) -> dict:
    """Return the agent name and answer. Errors become a readable answer."""

    try:
        return app.invoke({"question": question, "dag_id": dag_id})

    except Exception as error:
        logger.exception("Could not answer the question")
        return {"agent": "None", "answer": explain_error(error)}


def explain_error(error: Exception) -> str:

    if isinstance(error, requests.HTTPError) and error.response is not None:

        status = error.response.status_code
        service = (
            "Databricks"
            if DATABRICKS_HOST
            and (error.response.url or "").startswith(DATABRICKS_HOST)
            else "Airflow"
        )

        if status in (401, 403):
            return (
                f"{service} refused the request (HTTP {status}). "
                f"The {service} token in .env may have expired."
            )

        return f"{service} returned an error (HTTP {status})."

    if isinstance(error, requests.RequestException):
        return (
            "Airflow or Databricks could not be reached. Check that the "
            "Airflow VM is running and the addresses in .env are right."
        )

    # The Mistral client uses httpx.
    if isinstance(error, httpx.HTTPStatusError):
        return (
            f"Mistral returned an error (HTTP {error.response.status_code}). "
            "Check MISTRAL_API_KEY in .env and your usage limits."
        )

    if isinstance(error, SnowflakeError):
        return str(error)

    if isinstance(error, ValueError):
        return f"I couldn't answer that: {error}"

    return "Something went wrong. The details are in the application log."
