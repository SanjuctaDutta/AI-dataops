import logging
import os
from functools import lru_cache
from pathlib import PurePath

from langchain_chroma import Chroma
from langchain_mistralai import MistralAIEmbeddings

from config import CHROMA_DIR

logger = logging.getLogger(__name__)


def get_vector_db():

    embeddings = MistralAIEmbeddings(
        model="mistral-embed",
        api_key=os.getenv("MISTRAL_API_KEY")
    )

    return Chroma(
        persist_directory=CHROMA_DIR,
        embedding_function=embeddings
    )


@lru_cache(maxsize=1)
def get_retriever():

    return get_vector_db().as_retriever(
        search_type="mmr",
        search_kwargs={"k": 4}
    )


def search_docs(question: str) -> str:
    """Return the matching documentation, labelled by source file."""

    docs = get_retriever().invoke(question)

    if not docs:
        logger.warning(
            "No documentation found. Run: python -m rag.vector_store"
        )

    return "\n\n".join(
        f"[{PurePath(doc.metadata.get('source', 'unknown')).name}]\n"
        f"{doc.page_content}"
        for doc in docs
    )


def search_docs_optional(question: str) -> str:
    """Like search_docs, for agents that can still answer without docs."""

    try:
        return search_docs(question) or "No relevant documentation found."

    except Exception:
        logger.exception("Documentation search failed")
        return "Documentation search is unavailable."
