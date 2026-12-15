# Databricks notebook source
# MAGIC %md
# MAGIC # Employee ETL
# MAGIC
# MAGIC Reads raw employee CSV files from ADLS Gen2, cleans them, and writes:
# MAGIC
# MAGIC 1. a **Delta table** with every cleaned row and its review status
# MAGIC 2. a **Parquet export** that Snowflake loads
# MAGIC
# MAGIC It reprocesses all the raw files and overwrites the output, so running
# MAGIC it twice gives the same result.
# MAGIC
# MAGIC There are no keys here. The cluster needs access to the storage, for
# MAGIC example through a Unity Catalog external location.

# COMMAND ----------

import json

from pyspark.sql import functions as F
from pyspark.sql.window import Window

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Settings
# MAGIC `base_path` looks like `abfss://CONTAINER@ACCOUNT.dfs.core.windows.net`

# COMMAND ----------

dbutils.widgets.text("base_path", "")

BASE_PATH = dbutils.widgets.get("base_path").strip().rstrip("/")

if not BASE_PATH:
    raise ValueError("Set the base_path parameter")

RAW_PATH = f"{BASE_PATH}/raw/employees/"
CLEAN_PATH = f"{BASE_PATH}/cleaned/employees/"
EXPORT_PATH = f"{BASE_PATH}/exports/employees/"

REQUIRED_COLUMNS = ["employee_id", "employee_name", "department"]

# Change this to your company's approved list.
APPROVED_DEPARTMENTS = [
    "Engineering", "Finance", "HR", "Marketing", "Operations", "Sales"
]

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Read the raw data
# MAGIC Everything is read as text, so a value like `00123` keeps its zeros.

# COMMAND ----------

def read_raw(path):

    df = (
        spark.read
        .option("header", True)
        .option("recursiveFileLookup", True)
        .option("pathGlobFilter", "*.csv")
        .csv(path)
    )

    missing = [name for name in REQUIRED_COLUMNS if name not in df.columns]

    if missing:
        raise ValueError(f"Raw data is missing columns: {missing}")

    return df.select(
        *REQUIRED_COLUMNS,
        F.col("_metadata.file_modification_time").alias("file_time")
    )


raw_df = read_raw(RAW_PATH)
raw_count = raw_df.count()

if raw_count == 0:
    raise ValueError(f"No raw employee rows found in {RAW_PATH}")

print(f"Raw rows: {raw_count}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Clean the data

# COMMAND ----------

def tidy(column):
    """Trim, reduce repeated spaces to one, and turn empty text into null."""

    text = F.trim(F.regexp_replace(F.col(column), r"\s+", " "))

    return F.when(text != "", text)


def clean_text(df):
    """Tidy every column, then remove rows without an employee ID."""

    return (
        df
        .withColumn("employee_id", F.upper(tidy("employee_id")))
        .withColumn("employee_name", F.initcap(tidy("employee_name")))
        .withColumn("department", tidy("department"))
        .filter(F.col("employee_id").isNotNull())
    )


def remove_duplicates(df):
    """Keep one row per employee: from the newest file, then most complete."""

    newest_first = Window.partitionBy("employee_id").orderBy(
        F.col("file_time").desc(),
        F.col("department").isNull(),
        F.col("employee_name").isNull(),
        # Makes the choice the same on every run.
        F.col("employee_name"),
        F.col("department")
    )

    return (
        df
        .withColumn("row_number", F.row_number().over(newest_first))
        .filter("row_number = 1")
        .drop("row_number", "file_time")
    )


def check_departments(df):
    """Use the approved spelling, and flag rows that a person should review."""

    approved = F.create_map(*[
        F.lit(value)
        for name in APPROVED_DEPARTMENTS
        for value in (name.lower(), name)
    ])

    standard_name = F.element_at(approved, F.lower("department"))

    return (
        df
        .withColumn(
            "review_reason",
            F.concat_ws(
                "; ",
                F.when(F.col("employee_name").isNull(), "Missing name"),
                F.when(F.col("department").isNull(), "Missing department"),
                F.when(
                    F.col("department").isNotNull() & standard_name.isNull(),
                    "Department not approved"
                )
            )
        )
        .withColumn("needs_review", F.col("review_reason") != "")
        .withColumn(
            "department", F.coalesce(standard_name, F.col("department"))
        )
    )

# COMMAND ----------

with_ids_df = clean_text(raw_df)
with_ids_count = with_ids_df.count()

employees_df = (
    check_departments(remove_duplicates(with_ids_df))
    .withColumn("processed_at", F.current_timestamp())
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Save the Delta table
# MAGIC Delta replaces the old version in one step, so readers never see half
# MAGIC of the data.

# COMMAND ----------

if with_ids_count == 0:
    raise ValueError("No rows have an employee ID. Nothing was written.")

(
    employees_df.write
    .format("delta")
    .mode("overwrite")
    .option("overwriteSchema", True)
    .save(CLEAN_PATH)
)

# Read it back, so that the checks and the export use what was saved.
saved_df = spark.read.format("delta").load(CLEAN_PATH)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Check the result

# COMMAND ----------

totals = saved_df.agg(
    F.count("*").alias("rows"),
    F.countDistinct("employee_id").alias("ids"),
    F.sum(F.col("needs_review").cast("int")).alias("review")
).first()

if totals["rows"] != totals["ids"]:
    raise ValueError("Duplicate employee IDs found after cleaning")

summary = {
    "raw_rows": raw_count,
    "removed_missing_id": raw_count - with_ids_count,
    "removed_duplicates": with_ids_count - totals["rows"],
    "clean_rows": totals["rows"],
    "needs_review": totals["review"]
}

print(json.dumps(summary, indent=2))

# COMMAND ----------

saved_df.filter("needs_review").orderBy("employee_id").show(truncate=False)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Export Parquet for Snowflake
# MAGIC Snowflake should not read the Delta folder directly, because it can
# MAGIC also hold old files.

# COMMAND ----------

(
    saved_df
    .select(*REQUIRED_COLUMNS)
    .write
    .mode("overwrite")
    .parquet(EXPORT_PATH)
)

# COMMAND ----------

# Saved as the job's output, where the AI assistant can read it.
dbutils.notebook.exit(json.dumps(summary))
