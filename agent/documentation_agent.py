from config import get_llm
from prompts.prompt import DOCUMENTATION_PROMPT
from rag.retriever import search_docs


class DocumentationAgent:
    """Answers from the indexed docs only, without calling Airflow."""

    def run(self, dag_id: str, question: str):

        documentation = search_docs(question)

        if not documentation:
            return {
                "analysis": (
                    "The documentation index is empty. Build it with "
                    "`python -m rag.vector_store`, then ask again."
                )
            }

        chain = DOCUMENTATION_PROMPT | get_llm()

        response = chain.invoke(
            {"question": question, "documentation": documentation}
        )

        return {"analysis": response.content}
