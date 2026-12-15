# AI DataOps Copilot: technical documentation

This document explains how the project is built, configured, operated and extended. For a quick start, see [README.md](README.md).

## Contents

1. [Overview](#1-overview)
2. [Architecture](#2-architecture)
3. [The agents](#3-the-agents)
4. [Documentation search (RAG)](#4-documentation-search-rag)
5. [External APIs](#5-external-apis)
6. [Configuration](#6-configuration)
7. [Error handling](#7-error-handling)
8. [Security and data handling](#8-security-and-data-handling)
9. [Testing](#9-testing)
10. [Troubleshooting](#10-troubleshooting)
11. [Extending the project](#11-extending-the-project)
12. [Design decisions](#12-design-decisions)
13. [Known limits](#13-known-limits)
14. [The Airflow DAG](#14-the-airflow-dag)
15. [The Databricks notebook](#15-the-databricks-notebook)

## 1. Overview

**Problem.** When a pipeline fails or needs explaining, an engineer has to look in several places: the Airflow DAG and logs, the Databricks job and notebook, and the team's documentation.

**Solution.** The assistant takes a question in plain English, collects the relevant information from those systems, and answers with Mistral AI.

**The pipeline it works on.** By default it is `employee_etl_pipeline`. Airflow, on an Azure VM, triggers a Databricks job. The job runs a PySpark notebook that processes employee data in ADLS Gen2.

| Layer | Technology |
|---|---|
| Interface | Chainlit (web chat), terminal |
| Agent workflow | LangGraph, LangChain |
| Language model | Mistral AI (`mistral-large-latest`) |
| Documentation search | ChromaDB, `mistral-embed` |
| Orchestration | Apache Airflow 3 |
| Processing | Azure Databricks, PySpark |
| Serving layer (optional) | Snowflake |

## 2. Architecture

```mermaid
flowchart TD
    U[User] --> UI[Chainlit or terminal]
    UI --> ASK[graph/ask.py]
    ASK --> R{Router}
    R --> P[Pipeline agent]
    R --> M[Monitoring agent]
    R --> O[Optimization agent]
    R --> D[Documentation agent]
    R --> S[Snowflake agent]
    S & M --> SF[(Snowflake)]
    P & O --> CTX[DAG, job and notebook]
    M --> RUNS[Runs, logs and outputs]
    CTX & RUNS --> API[(Airflow and Databricks APIs)]
    P & M & O & D & S --> RAG[(ChromaDB)]
    P & M & O & D & S --> LLM[Mistral AI]
    LLM --> ASK
```

### What happens to a question

1. `app.py` or `chainlit_app.py` passes the question to `ask()` in `graph/ask.py`.
2. The router asks Mistral to classify the question. The reply must match a fixed schema with five allowed values.
3. LangGraph runs the matching agent.
4. The agent collects its context, fills in its prompt and calls Mistral.
5. `ask()` returns the agent's name and the answer. If something raised an error, it returns a readable message instead.

Each question is independent. The assistant does not remember earlier questions.

### Workflow state

The state is defined in `graph/state.py`:

| Field | Set by | Meaning |
|---|---|---|
| `question` | `ask()` | The user's question |
| `dag_id` | `ask()` | The DAG to look at |
| `next_agent` | Router | The chosen agent |
| `answer` | Agent | The final answer |
| `agent` | Agent | Display name of the agent that answered |

### Code map

| Path | Responsibility |
|---|---|
| `config.py` | Settings, the Mistral client and text trimming |
| `graph/router.py` | Chooses the agent |
| `graph/nodes.py` | Wraps each agent as a LangGraph node |
| `graph/workflow.py` | Builds the graph |
| `graph/ask.py` | Entry point and error messages |
| `agent/pipeline_context.py` | Collects DAG, job and notebook details |
| `tool/airflow_tool.py` | Airflow REST calls |
| `tool/databricks_tool.py` | Databricks job and run calls |
| `tool/notebook_tool.py` | Databricks notebook export |
| `tool/snowflake_tool.py` | Fixed Snowflake checks |
| `sql/` | Snowflake setup scripts |
| `dags/` | The Airflow DAG |
| `notebooks/` | The Databricks notebook |
| `sample_data/` | Invented raw data |
| `rag/` | Loads, indexes and searches `docs/` |
| `prompts/prompt.py` | All prompts |

## 3. The agents

### Pipeline agent

Explains what the pipeline does.

1. Reads the DAG details and source code from Airflow.
2. Finds the Databricks job ID in the source code.
3. Reads the job from Databricks and exports the source of every notebook in it.
4. Searches the documentation.
5. Answers from all of the above.

*Example:* "Explain the transformations in this pipeline."

### Monitoring agent

Explains the latest run and diagnoses failures.

```mermaid
flowchart TD
    A[Read last 30 runs] --> B[Read tasks and logs of the latest run]
    B --> C{Databricks run ID in the logs?}
    C -- Yes --> D[Read Databricks run and task outputs]
    C -- No --> E[Note that the job was never submitted]
    D --> S[Check Snowflake, if set up]
    E --> S
    S --> F[Search documentation]
    F --> G[Diagnose with Mistral]
```

- If some logs or Databricks details cannot be read, the agent records a note and carries on. The prompt tells the model to say what was missing.
- The run ID is searched for in the full log. The log is then trimmed to about 8,000 characters, keeping mostly the end, where errors usually are.

*Example:* "Why did the last run fail?"

### Optimization agent

Suggests improvements. It uses the same context as the pipeline agent, including each task's compute, retry and timeout settings. The prompt tells the model not to guess when compute settings are missing.

*Example:* "Is the cluster the right size for this job?"

### Documentation agent

Answers only from the files in `docs/`, and names the source file. It does not call Airflow or Databricks. If the documentation does not cover the question, it should say so.

*Example:* "Who should I contact if the pipeline keeps failing?"

### Snowflake agent

Checks that the data arrived and is usable. It is optional: until it is configured, it replies with setup instructions.

It runs three fixed queries:

| Check | Shows |
|---|---|
| Table health | Row count, duplicate IDs, missing values, time of last load |
| Load history | Files loaded by `COPY INTO` in the last 7 days, with row and error counts |
| Slow queries | The 5 slowest queries mentioning the table in the last 6 days |

The model never writes or runs SQL. If one check fails, the others still run. The monitoring agent also uses the first two checks, so it can spot a run that succeeded but left the table empty or out of date.

*Example:* "Did today's data reach Snowflake?"

## 4. Documentation search (RAG)

**Indexing** (`python -m rag.vector_store`):

1. Loads every `.txt` and `.md` file directly inside `docs/`.
2. Splits them into chunks of up to 500 characters, with a 100-character overlap.
3. Embeds them with `mistral-embed`.
4. Clears the old index and stores the new one in `chroma_db/`.

**Searching:** each question retrieves four chunks using maximal marginal relevance (MMR), which favours relevant chunks that are not near-duplicates of each other.

The index does not update itself. Run the command again whenever `docs/` changes.

## 5. External APIs

Every Airflow and Databricks call is a `GET` with a 30-second timeout. Nothing is triggered or changed.

| Service | Endpoint | Used for |
|---|---|---|
| Airflow | `/api/v2/dags/{dag_id}` | DAG details |
| Airflow | `/api/v2/dagSources/{dag_id}` | DAG source code |
| Airflow | `/api/v2/dags/{dag_id}/dagRuns` | Run history |
| Airflow | `.../dagRuns/{run_id}/taskInstances` | Task states |
| Airflow | `.../taskInstances/{task_id}/logs/{try}` | Task logs |
| Databricks | `/api/2.2/jobs/get` | Job settings |
| Databricks | `/api/2.2/jobs/runs/get` | Run and task states |
| Databricks | `/api/2.1/jobs/runs/get-output` | Output and errors |
| Databricks | `/api/2.0/workspace/export` | Notebook source |

## 6. Configuration

Set these in `.env`. Start from `.env.example`.

| Variable | Required | Description |
|---|---|---|
| `MISTRAL_API_KEY` | Yes | Mistral API key |
| `AIRFLOW_URL` | Yes | Airflow address, such as `http://host:8080` |
| `AIRFLOW_TOKEN` | Yes | Airflow API bearer token |
| `DATABRICKS_HOST` | Yes | Workspace URL, including `https://` |
| `DATABRICKS_TOKEN` | Yes | Databricks access token |
| `DAG_ID` | No | DAG to analyse. Default: `employee_etl_pipeline` |
| `MISTRAL_MODEL` | No | Chat model. Default: `mistral-large-latest` |

Snowflake settings are optional:

| Variable | Default |
|---|---|
| `SNOWFLAKE_ACCOUNT` | None. Format: `ORG-ACCOUNT` |
| `SNOWFLAKE_USER` | None |
| `SNOWFLAKE_PRIVATE_KEY_FILE` | None |
| `SNOWFLAKE_ROLE` | `DATAOPS_READER` |
| `SNOWFLAKE_WAREHOUSE` | `DATAOPS_WH` |
| `SNOWFLAKE_DATABASE` | `DATAOPS` |
| `SNOWFLAKE_SCHEMA` | `HR` |
| `SNOWFLAKE_TABLE` | `EMPLOYEES` |
| `SNOWFLAKE_STAGING_TABLE` | `EMPLOYEES_STAGING` |

These are constants in `config.py`:

| Constant | Default | Meaning |
|---|---|---|
| `REQUEST_TIMEOUT` | 30 | Seconds to wait for each API call |
| `MAX_LOG_CHARS` | 8000 | Log text sent to the model per task |
| `RUN_HISTORY_LIMIT` | 30 | Runs shown to the monitoring agent |

## 7. Error handling

| Situation | Result |
|---|---|
| The router's answer is not a valid agent | The pipeline agent is used and a warning is logged |
| A run failed before Databricks started | Diagnosed from the Airflow logs |
| Some logs or Databricks details are unavailable | The answer uses what is available |
| Documentation search fails | The documentation agent reports an error. The others answer without it |
| Airflow or Databricks returns 401 or 403 | The user is told that the token may have expired |
| A service cannot be reached | The user is told to check the VM and the addresses |
| Anything else | The user sees a general message. The full error is in the log |

## 8. Security and data handling

- Secrets live in `.env`, which Git ignores. Never commit it.
- Use tokens with read-only permissions where possible. The project never writes to Airflow or Databricks.
- The Snowflake role can read one table and the load history. Employee rows are never sent to Mistral, only counts. Quoted values in query text and load errors are hidden, but unquoted values, such as numbers, are not.
- The Snowflake private key is not encrypted. Keep it outside the project and share it with no one.
- Only selected cluster fields are sent to Mistral. Spark configuration, environment variables and init scripts are left out because they can contain secrets.
- DAG details, logs, notebook code and notebook output **are** sent to Mistral. Do not print secrets or personal data in them, and check that your organisation allows this.
- The prompt tells the monitoring agent to treat logs as data, not instructions. This lowers the risk of prompt injection but does not remove it.
- The web chat has no login. Do not expose it to the internet without adding authentication.

## 9. Testing

```bash
pip install pytest
python -m pytest
```

The 34 tests use fake services and need no keys. Two of them run the notebook on local Spark, and are skipped unless `pyspark` and Java are installed. They cover routing and its fallback, early failures, unavailable services, log parsing and trimming, job ID detection, removal of cluster secrets, Snowflake checks and expired-token messages.

They do not measure the quality of the model's answers. To do that, break the pipeline deliberately in known ways, ask for a diagnosis each time, and record how many are correct.

## 10. Troubleshooting

| Problem | Likely cause | What to do |
|---|---|---|
| "The token may have expired" | Airflow or Databricks token expired | Create a new token and update `.env`, then restart the app |
| "Airflow or Databricks could not be reached" | VM stopped, wrong address or blocked port | Start the VM, then check the URL and network rules |
| "No Databricks job ID found" | The ID is not a number in the DAG file | Write it in the DAG, such as `job_id=123` |
| "The documentation index is empty" | The index has not been built | Run `python -m rag.vector_store` |
| Answers miss recent documentation | The index is out of date | Run the same command again |
| `ModuleNotFoundError` for `config` or `rag` | Run from the wrong folder | Run commands from the project root |
| "Snowflake login failed" | Wrong account, user or key, or the trial has ended | Check the `SNOWFLAKE_` settings and SNOWFLAKE.md |
| "Mistral returned an error" | Invalid key or usage limit | Check `MISTRAL_API_KEY` and your Mistral account |

## 11. Extending the project

### Add an agent

1. Create a class in `agent/` with `run(self, dag_id, question)` that returns a dictionary with an `"analysis"` key.
2. Add its prompt to `prompts/prompt.py`.
3. Add it to `NODES` in `graph/nodes.py`.
4. Add its name to `Route` in `graph/router.py`, and describe it in `ROUTER_PROMPT`.
5. Add it to the list in `tests/test_router.py`.

The graph picks up new entries in `NODES` automatically.

### Add documentation

Put a `.txt` or `.md` file in `docs/` and rebuild the index.

### Possible next steps

- Azure Data Factory as a second orchestrator
- Incident history stored in Snowflake, so past fixes can be found
- Rerunning a failed job after a person approves it
- Alerts when a run fails, instead of waiting for a question

## 12. Design decisions

**A router with fixed steps, not free tool choice.** The model picks the agent, but the code decides which APIs to call. This is predictable, cheap and easy to test. The cost is flexibility: the assistant cannot investigate in a way that was not planned.

**Structured output for routing.** Free text such as `monitoring.` would not match a node name and would stop the workflow. A schema with five allowed values, plus a default, avoids that.

**Partial answers over failures.** A diagnosis tool is most needed when systems are broken, so the monitoring agent works with whatever it can collect.

**Read-only access.** The assistant advises and a person acts.

## 13. Known limits

- It works on one DAG at a time, set by `DAG_ID`.
- Logs are read for the latest run and the latest attempt of each task only.
- Databricks run IDs are found by matching the Airflow operator's log message `Run submitted with run_id:`. Other operators or message formats are not detected.
- Job IDs read from Airflow Variables at runtime are not supported.
- There is no conversation memory.
- Snowflake checks cover one table with fixed column names.
- A Snowflake load that fails completely may not appear in the load history. The Airflow log shows the error.
- Very large notebooks are not trimmed and could exceed the model's input limit.

## 14. The Airflow DAG

`dags/employee_etl_pipeline.py` runs on the Airflow server, not with the assistant.

```mermaid
flowchart LR
    A[run_databricks_employee_job] --> B[load_snowflake]
```

| Task | What it does |
|---|---|
| `run_databricks_employee_job` | Starts the Databricks job and waits for it to finish |
| `load_snowflake` | Calls `LOAD_EMPLOYEES()` in Snowflake. Only exists when `LOAD_SNOWFLAKE` is `True` |

It runs daily at midnight UTC, one run at a time. Each task is retried once after 5 minutes.

### Deploy it

1. Set `DATABRICKS_JOB_ID` to your job's ID. Until you do, Airflow shows an import error for this DAG.
2. Compare the schedule, connection name and task settings with the DAG already on the server, and carry over anything you need.
3. Back up the old file and move it out of the DAGs folder. Two files must not use the same DAG ID.
4. Copy the new file into the DAGs folder.
5. Check that `airflow dags list-import-errors` shows nothing for it, then trigger a run.

It needs an Airflow connection called `databricks_default`, and `snowflake_default` if the Snowflake step is on.

## 15. The Databricks notebook

`notebooks/employee_etl.py` turns the raw CSV files into clean data.

```mermaid
flowchart LR
    A[raw/employees] --> B[Clean and check]
    B --> C[cleaned/employees, Delta]
    C --> D[exports/employees, Parquet]
```

| Step | What it does |
|---|---|
| Read | Loads every CSV under `raw/employees/` as text |
| Clean | Trims spaces, sets names to proper case, removes rows without an employee ID |
| Remove duplicates | Keeps one row per employee: from the newest file, then the most complete |
| Check departments | Uses the approved spelling, and flags missing or unknown departments and missing names |
| Save | Overwrites the Delta table |
| Validate | Fails if an employee ID appears twice |
| Export | Writes three columns as Parquet for Snowflake |

Flagged rows are kept, with `needs_review` and `review_reason` columns in the Delta table. A misspelled department is flagged, not guessed.

The notebook is a full load: it reads every raw file each time and replaces the output. An employee who is missing from the newest file but present in an older one is therefore kept.

### Set it up

1. Upload `sample_data/raw/` to your ADLS container, so that the file is at `raw/employees/employees.csv`.
2. Give Databricks access to the container. With Unity Catalog, create a storage credential and an external location for it.
3. In Databricks, import `notebooks/employee_etl.py` into your workspace.
4. Run it with `base_path` set to `abfss://CONTAINER@ACCOUNT.dfs.core.windows.net`.
5. Create a job with this notebook and the same `base_path` parameter.
6. Copy the job's ID into `DATABRICKS_JOB_ID` in the DAG.

With the sample file, the output should be:

```json
{
  "raw_rows": 16,
  "removed_missing_id": 2,
  "removed_duplicates": 2,
  "clean_rows": 12,
  "needs_review": 4
}
```

This summary is the job's output, so the monitoring agent can read it.
