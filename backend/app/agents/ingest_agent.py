"""
IngestAgent — Full document ingestion pipeline.

Responsibility:
    End-to-end ingestion of uploaded industrial documents (PDF, DOCX, TXT).
    Pipeline:
      1. Extract text per-page using pdfplumber (PDF) or python-docx (DOCX).
      2. Chunk text with RecursiveCharacterTextSplitter (~500 tokens / chunk).
      3. Embed chunks with sentence-transformers "all-MiniLM-L6-v2" (local, no API).
      4. Upsert chunk embeddings + metadata into ChromaDB, one collection per category.
      5. Update Document.status in PostgreSQL to "indexed" (or "failed" on error).
      6. Invalidate the BM25 cache for the affected collection so QueryAgent
         rebuilds on next query.

Celery task: ingest_document_task(document_id)
  — Triggered by /api/upload after saving the file.
  — Uses asyncio.run() to bridge into async SQLAlchemy session.
  — Core logic in run_ingest() for direct testability (no Celery needed in tests).
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import TYPE_CHECKING, Any, Generator

import chromadb
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.document import Document

logger = logging.getLogger(__name__)

# ── Singleton: embedding model (loaded once per process) ──────────────────────
_embedding_model: Any = None


def get_embedding_model() -> Any:
    """Lazy-load and cache the SentenceTransformer model."""
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading SentenceTransformer model: %s", settings.EMBEDDING_MODEL)
        _embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _embedding_model


# ── Singleton: ChromaDB client ────────────────────────────────────────────────
_chroma_client: chromadb.ClientAPI | None = None


_CHROMA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "chroma_db")
)


def get_chroma_client() -> chromadb.ClientAPI:
    """Return the module-level ChromaDB client (HTTP or Persistent for local/tests)."""
    global _chroma_client
    if _chroma_client is None:
        if settings.TESTING:
            _chroma_client = chromadb.EphemeralClient()
        elif settings.CHROMA_HOST == "local":
            _chroma_client = chromadb.PersistentClient(path=_CHROMA_DIR)
        else:
            try:
                import socket
                with socket.create_connection((settings.CHROMA_HOST, int(settings.CHROMA_PORT)), timeout=1.5):
                    pass
                _chroma_client = chromadb.HttpClient(
                    host=settings.CHROMA_HOST, port=settings.CHROMA_PORT
                )
                _chroma_client.heartbeat()
            except Exception:
                logger.info(
                    "ChromaDB HTTP server unavailable at %s:%s, falling back to local PersistentClient (%s)",
                    settings.CHROMA_HOST,
                    settings.CHROMA_PORT,
                    _CHROMA_DIR,
                )
                _chroma_client = chromadb.PersistentClient(path=_CHROMA_DIR)
    return _chroma_client


def _set_chroma_client(client: chromadb.ClientAPI) -> None:
    """Override the client — used in integration tests."""
    global _chroma_client
    _chroma_client = client


# ── Collection name normalisation ─────────────────────────────────────────────


def _collection_name(category: str) -> str:
    """
    Convert a category string to a valid ChromaDB collection name.
    Rules: 3-63 chars, alphanumeric + underscores/hyphens, starts/ends alphanum.
    """
    safe = re.sub(r"[^a-z0-9]+", "_", category.lower()).strip("_")
    safe = f"cat_{safe}"[:63]
    # Ensure at least 3 chars
    return safe if len(safe) >= 3 else safe + "___"[: 3 - len(safe)]


# ── Text extraction ───────────────────────────────────────────────────────────


def _extract_text(file_path: str) -> Generator[tuple[int, str], None, None]:
    """
    Extract (page_number, text) tuples from a document file.
    Supports: .pdf (pdfplumber), .docx (python-docx), .txt (raw read).

    Yields one tuple per page (PDF) or one tuple for the full document (DOCX/TXT).
    """
    ext = os.path.splitext(file_path)[-1].lower()

    if ext == ".pdf":
        import pdfplumber  # type: ignore[import]

        with pdfplumber.open(file_path) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                if text.strip():
                    yield page_num, text

    elif ext == ".docx":
        from docx import Document as DocxDocument  # type: ignore[import]

        doc = DocxDocument(file_path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        if paragraphs:
            yield 1, "\n".join(paragraphs)

    elif ext in {".txt", ".csv"}:
        with open(file_path, encoding="utf-8", errors="ignore") as fh:
            content = fh.read().strip()
        if content:
            yield 1, content

    else:
        raise ValueError(f"Unsupported file extension: {ext}")


# ── Text chunking ─────────────────────────────────────────────────────────────

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=settings.CHUNK_SIZE,
    chunk_overlap=settings.CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", " ", ""],
)


def _chunk_page(text: str) -> list[str]:
    """Split a page's text into overlapping chunks."""
    return _splitter.split_text(text)


# ── Core ingest logic (async, testable without Celery) ───────────────────────


async def run_ingest(
    document_id: int,
    db: AsyncSession,
    chroma_client: chromadb.ClientAPI | None = None,
    model: SentenceTransformer | None = None,
) -> dict:
    """
    Ingest a single document by its DB primary key.

    Args:
        document_id: PK in the documents table.
        db:          Async SQLAlchemy session (injected for testability).
        chroma_client: Override ChromaDB client (uses module singleton if None).
        model:       Override embedding model (uses module singleton if None).

    Returns:
        {"status": "indexed"|"failed", "chunks_indexed": int, "error": str|None}
    """
    client = chroma_client or get_chroma_client()
    embed_model = model or get_embedding_model()

    # 1. Load Document record
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalars().first()
    if doc is None:
        return {
            "status": "failed",
            "chunks_indexed": 0,
            "error": f"Document {document_id} not found",
        }

    # Mark as processing
    doc.status = "processing"
    await db.commit()

    file_path = doc.file_path
    category = doc.category or "general"
    coll_name = _collection_name(category)

    chunks_indexed = 0
    try:
        collection = client.get_or_create_collection(
            name=coll_name,
            metadata={"hnsw:space": "cosine"},
        )
        try:
            collection.delete(where={"doc_id": document_id})
            collection.delete(where={"doc_id": str(document_id)})
        except Exception:
            pass

        chunk_ids: list[str] = []
        chunk_texts: list[str] = []
        chunk_metas: list[dict] = []

        # 2. Extract text per page
        for page_num, page_text in _extract_text(file_path):
            # 3. Chunk each page
            for chunk_idx, chunk in enumerate(_chunk_page(page_text)):
                chunk_id = f"doc{document_id}_p{page_num}_c{chunk_idx}"
                chunk_ids.append(chunk_id)
                chunk_texts.append(chunk)
                chunk_metas.append(
                    {
                        "doc_id": document_id,
                        "filename": doc.filename,
                        "page": page_num,
                        "category": category,
                        "chunk_index": chunk_idx,
                    }
                )

        if not chunk_texts:
            raise ValueError("No text extracted from document — file may be empty or unreadable.")

        # 4. Embed all chunks in one batched call
        logger.info("Embedding %d chunks for document %d", len(chunk_texts), document_id)
        embeddings: list[list[float]] = embed_model.encode(
            chunk_texts,
            batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,
        ).tolist()

        # 5. Upsert to ChromaDB in batches of 100
        batch_size = 100
        for i in range(0, len(chunk_ids), batch_size):
            collection.upsert(
                ids=chunk_ids[i : i + batch_size],
                documents=chunk_texts[i : i + batch_size],
                embeddings=embeddings[i : i + batch_size],
                metadatas=chunk_metas[i : i + batch_size],
            )
        chunks_indexed = len(chunk_ids)
        # 5b. Update Knowledge Graph for this document
        try:
            from app.agents.knowledge_graph_agent import (
                update_knowledge_graph_from_chunks,
            )

            update_knowledge_graph_from_chunks(chunk_texts, category=category)
        except Exception as kg_exc:
            logger.warning("Knowledge Graph update failed for document %d: %s", document_id, kg_exc)

        # 6. Invalidate BM25 cache for this collection so next query rebuilds
        from app.agents.query_agent import (
            invalidate_bm25_cache,
        )  # avoid circular at module level

        invalidate_bm25_cache(coll_name)

        # 7. Update status
        doc.status = "indexed"
        await db.commit()
        logger.info(
            "Document %d indexed: %d chunks in collection '%s'",
            document_id,
            chunks_indexed,
            coll_name,
        )
        return {"status": "indexed", "chunks_indexed": chunks_indexed, "error": None}

    except Exception as exc:
        logger.exception("Ingest failed for document %d: %s", document_id, exc)
        doc.status = "failed"
        await db.commit()
        return {"status": "failed", "chunks_indexed": chunks_indexed, "error": str(exc)}


# ── Celery task wrapper ───────────────────────────────────────────────────────


@celery_app.task(bind=True, name="ingest_agent.ingest_document_task", max_retries=3)
def ingest_document_task(self, document_id: int) -> dict:
    """
    Celery task: bridges into async run_ingest via asyncio.run().
    Triggered by /api/upload after saving the file to disk.
    Retries up to 3 times on unhandled exceptions.
    """

    async def _run():
        async with AsyncSessionLocal() as db:
            return await run_ingest(document_id, db)

    try:
        return asyncio.run(_run())
    except Exception as exc:
        logger.exception("Celery ingest task failed (doc %d): %s", document_id, exc)
        raise self.retry(exc=exc, countdown=30)
