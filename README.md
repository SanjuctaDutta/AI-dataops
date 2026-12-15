# AI DataOps Copilot

Ask questions in plain English about an ETL pipeline that runs on Apache Airflow and Azure Databricks. It can also check the data after it is loaded into Snowflake. The assistant collects the DAG, job, notebook, logs and team documentation, then answers with Mistral AI.

For the architecture, configuration, troubleshooting and design decisions, see [DOCUMENTATION.md](DOCUMENTATION.md).

## How it works

A LangGraph router uses the model to classify each question and sends it to one of five agents:

| Agent | Answers | Uses |
|---|---|---|
| Pipeline | "Explain this pipeline" | DAG, Databricks job, notebook, docs |
| Monitoring | "Why did the last run fail?" | Airflow logs, run history, Databricks output, docs |
| Optimization | "How can I make this faster?" | DAG, job and compute settings, notebook, docs |
| Documentation | "Who owns this pipeline?" | Docs only (RAG with ChromaDB) |
| Snowflake (optional) | "Did today's data load? Any duplicates?" | Row counts, load history, slow queries, docs |

Each agent runs a fixed sequence of steps. The model chooses the agent and writes the answer, but it does not choose which tools to call. All access to Airflow, Databricks and Snowflake is read-only.

## Setup

Requires Python 3.12 or later, Airflow 3 (REST API v2) and a Databricks workspace.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS and Linux
pip install -r requirement.txt
```

Copy `.env.example` to `.env` and fill it in. Then build the documentation index, and rebuild it whenever `docs/` changes:

```bash
python -m rag.vector_store
```

To add Snowflake, follow [SNOWFLAKE.md](SNOWFLAKE.md). Everything else works without it.

## Run

```bash
chainlit run chainlit_app.py    # web chat
python app.py                   # terminal
```

## Test

```bash
pip install pytest
python -m pytest
```

The tests use fake services, so they need no keys.

## Project layout

```
agent/     The five agents
graph/     Router, LangGraph workflow and error handling
tool/      Airflow, Databricks and Snowflake access
sql/       Snowflake setup scripts
dags/      The Airflow DAG, to copy to the Airflow server
notebooks/ The Databricks notebook that cleans the data
sample_data/  Invented raw data with deliberate mistakes
rag/       Document loading, index and search
prompts/   Prompts
docs/      Documentation that gets indexed
tests/     Unit tests
config.py  Settings
```

## Limits

- Logs are read for the latest run only. For the 30 most recent runs, only the state and times are available.
- The Databricks job ID must be a number in the DAG file. IDs read from Airflow Variables at runtime are not supported.
- Logs, notebook code and notebook output are sent to Mistral. Check that this is allowed before using it with sensitive data.
