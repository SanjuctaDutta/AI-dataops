"""Runs the Databricks notebook on local Spark.

Skipped unless pyspark and Java are installed: pip install pyspark
Delta is replaced by Parquet here, because it needs an extra download.
"""

import json
import shutil
from types import SimpleNamespace

import pytest

from config import PROJECT_ROOT

pytest.importorskip("pyspark")

NOTEBOOK = PROJECT_ROOT / "notebooks" / "employee_etl.py"
SAMPLE = PROJECT_ROOT / "sample_data" / "raw"


@pytest.fixture(scope="module")
def spark():
    from pyspark.sql import SparkSession

    try:
        session = (
            SparkSession.builder.master("local[1]")
            .config("spark.sql.shuffle.partitions", 1)
            .config("spark.ui.enabled", False)
            .getOrCreate()
        )
    except Exception as error:
        pytest.skip(f"Spark could not start: {error}")

    yield session
    session.stop()


def run_notebook(spark, base_path):

    output = []
    dbutils = SimpleNamespace(
        widgets=SimpleNamespace(
            text=lambda name, default: None,
            get=lambda name: str(base_path)
        ),
        notebook=SimpleNamespace(exit=output.append)
    )
    source = NOTEBOOK.read_text(encoding="utf-8").replace(
        '"delta"', '"parquet"'
    )
    exec(compile(source, str(NOTEBOOK), "exec"),
         {"spark": spark, "dbutils": dbutils})

    return json.loads(output[0])


def test_sample_data_is_cleaned(spark, tmp_path):
    shutil.copytree(SAMPLE, tmp_path / "raw")

    expected = {
        "raw_rows": 16,
        "removed_missing_id": 2,
        "removed_duplicates": 2,
        "clean_rows": 12,
        "needs_review": 4,
    }
    assert run_notebook(spark, tmp_path) == expected
    # A second run must not add rows.
    assert run_notebook(spark, tmp_path) == expected

    rows = {
        row["employee_id"]: row
        for row in spark.read.parquet(str(tmp_path / "cleaned/employees"))
        .collect()
    }
    assert rows["E001"]["employee_name"] == "Priya Sharma"
    assert rows["E001"]["department"] == "Engineering"
    assert rows["E006"]["employee_name"] == "Sara Khan"
    assert rows["E006"]["department"] == "HR"
    assert rows["E009"]["department"] == "Operations"
    assert {
        key: row["review_reason"]
        for key, row in rows.items() if row["needs_review"]
    } == {
        "E004": "Department not approved",
        "E005": "Missing department",
        "E007": "Missing name",
        "E011": "Department not approved",
    }

    export = spark.read.parquet(str(tmp_path / "exports/employees"))
    assert export.columns == ["employee_id", "employee_name", "department"]
    assert export.count() == 12


def test_no_raw_data_fails_without_writing(spark, tmp_path):
    folder = tmp_path / "raw/employees"
    folder.mkdir(parents=True)
    (folder / "employees.csv").write_text(
        "employee_id,employee_name,department\n"
    )
    with pytest.raises(ValueError, match="No raw employee rows"):
        run_notebook(spark, tmp_path)
    assert not (tmp_path / "cleaned").exists()
