import base64
import requests
import os

from config import REQUEST_TIMEOUT

DATABRICKS_HOST = (os.getenv("DATABRICKS_HOST") or "").rstrip("/")
DATABRICKS_TOKEN = os.getenv("DATABRICKS_TOKEN")

headers = {
    "Authorization": f"Bearer {DATABRICKS_TOKEN}"
}


def export_notebook(notebook_path: str) -> str:
    """
    Export a Databricks notebook and return its source code.

    Args:
        notebook_path (str): Workspace path of the notebook.

    Returns:
        str: Decoded notebook source code.

    Raises:
        requests.exceptions.HTTPError: If the export request fails.
        ValueError: If notebook content is missing.
    """

    url = f"{DATABRICKS_HOST}/api/2.0/workspace/export"

    response = requests.get(
        url,
        headers=headers,
        params={
            "path": notebook_path,
            "format": "SOURCE"
        },
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    data = response.json()

    if "content" not in data:
        raise ValueError("Notebook content not found.")

    notebook_source = base64.b64decode(
        data["content"]
    ).decode("utf-8")

    return notebook_source
