from agent.pipeline_context import collect_pipeline_context
from config import get_llm
from prompts.prompt import PIPELINE_ANALYSIS_PROMPT
from rag.retriever import search_docs_optional


class PipelineAgent:

    def run(self, dag_id: str, question: str):

        context = collect_pipeline_context(dag_id)

        chain = PIPELINE_ANALYSIS_PROMPT | get_llm()

        response = chain.invoke(
            {
                "question": question,
                "documentation": search_docs_optional(question),
                **context
            }
        )

        return {**context, "analysis": response.content}
