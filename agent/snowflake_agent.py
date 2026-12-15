from config import get_llm
from prompts.prompt import SNOWFLAKE_ANALYSIS_PROMPT
from rag.retriever import search_docs_optional
from tool.snowflake_tool import get_snowflake_status, is_configured


class SnowflakeAgent:
    """Checks loads, freshness, data quality and slow queries."""

    def run(self, dag_id: str, question: str):

        if not is_configured():
            return {
                "analysis": (
                    "Snowflake is not set up yet. Follow SNOWFLAKE.md, then "
                    "add the SNOWFLAKE_ settings to .env and restart."
                )
            }

        status = get_snowflake_status(include_queries=True)

        chain = SNOWFLAKE_ANALYSIS_PROMPT | get_llm()

        response = chain.invoke(
            {
                "question": question,
                "snowflake": status,
                "documentation": search_docs_optional(question)
            }
        )

        return {"analysis": response.content, "snowflake": status}
