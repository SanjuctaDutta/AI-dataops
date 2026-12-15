"""Build the documentation index: python -m rag.vector_store"""

from rag.document_loader import load_documents
from rag.retriever import get_vector_db


def create_vector_store():

    chunks = load_documents()

    vector_db = get_vector_db()

    # Start clean, so that a rebuild never leaves duplicate or old chunks.
    vector_db.reset_collection()
    vector_db.add_documents(chunks)

    print(f"Indexed {len(chunks)} chunks.")

    return vector_db


if __name__ == "__main__":
    create_vector_store()
