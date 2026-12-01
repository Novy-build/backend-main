"""Index approved Novy documentation through the local Ollama embedding model."""

from __future__ import annotations

import asyncio

from app.application.assistant.knowledge import index_knowledge_documents
from app.infrastructure.assistant.knowledge_ingestion import load_knowledge_documents
from app.infrastructure.assistant.ollama import OllamaAssistantModel
from app.infrastructure.config import get_settings
from app.infrastructure.database import create_engine, create_session_factory
from app.infrastructure.persistence.assistant_knowledge_repository import (
    SqlAlchemyAssistantKnowledgeRepository,
)


async def _run() -> None:
    settings = get_settings()
    paths = settings.assistant_knowledge_path_list
    if not paths:
        raise SystemExit("Set NOVY_ASSISTANT_KNOWLEDGE_PATHS before indexing documentation.")
    documents = load_knowledge_documents(paths)
    if not documents:
        raise SystemExit("No supported documentation files were found.")
    ollama = OllamaAssistantModel(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        embedding_model=settings.ollama_embedding_model,
        timeout_seconds=settings.assistant_timeout_seconds,
        context_length=settings.ollama_context_length,
        max_output_tokens=settings.assistant_max_output_tokens,
        embedding_dimensions=settings.ollama_embedding_dimensions,
        keep_alive=settings.ollama_keep_alive,
    )
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            sources, chunks = await index_knowledge_documents(
                documents,
                embeddings=ollama,
                repository=SqlAlchemyAssistantKnowledgeRepository(session),
                embedding_model=settings.ollama_embedding_model,
            )
    finally:
        await ollama.aclose()
        await engine.dispose()
    print(f"Indexed {sources} sources and {chunks} chunks.")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
