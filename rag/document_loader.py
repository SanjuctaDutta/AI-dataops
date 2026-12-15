from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import DOCS_DIR


def load_documents():
    """Load and split every .txt and .md file in docs/."""

    documents = [
        Document(
            page_content=path.read_text(encoding="utf-8"),
            metadata={"source": path.name}
        )
        for path in sorted(DOCS_DIR.iterdir())
        if path.suffix in (".txt", ".md")
    ]

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=100
    )

    return splitter.split_documents(documents)
