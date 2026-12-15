# Adding Snowflake

Snowflake becomes the last step of the pipeline, and the assistant checks that the data arrived.

```mermaid
flowchart LR
    A[Airflow] --> D[Databricks]
    D --> P[Parquet export in ADLS Gen2]
    P --> S[(Snowflake)]
    S --> C[AI DataOps Copilot]
```

Do Part 1 first. It uses sample data and needs no Azure changes.

## Part 1: try it with sample data

### 1. Create a trial account

Go to [signup.snowflake.com](https://signup.snowflake.com). The trial lasts 30 days or until the free credits run out, and needs no credit card.

Choose **Microsoft Azure** and the same region as your storage account. This avoids extra transfer cost and delay in Part 2.

### 2. Create a key

Snowflake service users log in with a key pair instead of a password. In the project folder:

```bash
pip install -r requirement.txt
python create_snowflake_key.py
```

This saves a private key in the `.snowflake` folder of your user profile, and prints the public key. Never share the private key.

### 3. Run the setup

1. Open `sql/1_setup.sql` and replace `PASTE_PUBLIC_KEY_HERE` with the public key.
2. Paste the script into a Snowflake SQL worksheet and run all of it.
3. Note the `SNOWFLAKE_ACCOUNT` value in the last result.
4. Run `sql/2_sample_data.sql` in the same way.

### 4. Connect the assistant

Add to `.env`:

```
SNOWFLAKE_ACCOUNT=YOURORG-YOURACCOUNT
SNOWFLAKE_USER=DATAOPS_ASSISTANT
SNOWFLAKE_PRIVATE_KEY_FILE=~/.snowflake/dataops_reader.p8
```

Restart the app and ask: "Are there any data quality problems in Snowflake?"

It should report 6 rows, 1 duplicate ID row, 1 missing name and 1 missing department. The load history is empty at this point, because the sample data is not loaded from files.

## Part 2: load the real pipeline output

You need permission to approve applications and assign roles in Azure.

### 1. Export Parquet from the notebook

Do not load a Delta table's folder directly. It can also contain old files that are no longer part of the table. Export the current data to its own folder at the end of the notebook:

```python
(
    employees_df
    .select("employee_id", "employee_name", "department")
    .write.mode("overwrite")
    .parquet(
        "abfss://YOUR_CONTAINER@YOUR_ACCOUNT.dfs.core.windows.net"
        "/exports/employees/"
    )
)
```

Change the names to match your DataFrame and columns. The exported names must match the Snowflake columns. Upper or lower case does not matter.

### 2. Let Snowflake read the folder

1. In `sql/3_azure_load.sql`, replace `YOUR_TENANT_ID`, `YOUR_ACCOUNT` and `YOUR_CONTAINER`.
2. Run the script up to the line that says `STOP`.
3. Open the `AZURE_CONSENT_URL` from the result and accept.
4. In the Azure portal, open the storage account, then **Access Control (IAM)**. Give the **Storage Blob Data Reader** role to the application named in `AZURE_MULTI_TENANT_APP_NAME`. Search for the part before the underscore. It can take a while to appear.

### 3. Load the data

1. Create a second key for Airflow: `python create_snowflake_key.py dataops_airflow`
2. Replace `PASTE_AIRFLOW_PUBLIC_KEY_HERE` with that public key.
3. Run the rest of the script. `LIST` should show your files, and `CALL LOAD_EMPLOYEES()` should report the number of rows.

This replaces the sample data.

### 4. Add the step to Airflow

On the Airflow VM, install the provider in Airflow's environment:

```bash
pip install apache-airflow-providers-snowflake
```

Copy `dataops_airflow.p8` to the VM so that only the Airflow user can read it. Then create a Snowflake connection called `snowflake_default` with user `DATAOPS_AIRFLOW`, role `DATAOPS_LOADER`, your account, the warehouse `DATAOPS_WH`, the database `DATAOPS` and the private key file.

The load step is already in `dags/employee_etl_pipeline.py`. Set `LOAD_SNOWFLAKE = True` there and copy the file to the VM. See [The Airflow DAG](DOCUMENTATION.md#14-the-airflow-dag).

If the load fails or finds no rows, the task fails and `EMPLOYEES` keeps its previous data.

## Cost

The warehouse is the smallest size and stops after 60 idle seconds. Each question to the Snowflake agent or the monitoring agent can wake it. When the trial ends, the account is suspended, and the monitoring agent carries on without Snowflake.

## Removing it

Delete the `SNOWFLAKE_` lines from `.env`. The rest of the assistant is not affected.
