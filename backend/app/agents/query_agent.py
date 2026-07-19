"""
QueryAgent — Hybrid retrieval + Groq-powered answer generation.

Responsibility:
    1. Embed the user question with sentence-transformers "all-MiniLM-L6-v2".
    2. Run cosine similarity search against all ChromaDB collections (top_k=5 each).
    3. Run BM25 keyword search over the same collections (top_k=5 each).
       BM25 index is cached per collection in memory; rebuilt on cache miss or
       after IngestAgent invalidates the cache on a new document.
    4. Merge and deduplicate results from both retrieval paths.
    5. Build a grounded context string with source citations.
    6. Call Groq API (llama-3.3-70b-versatile) with 2 retries + exponential backoff.
    7. Return answer text, cited sources (filename + page), and confidence score.

NOTE — Ollama local fallback is DISABLED in Phase 2.
  The dev machine lacks sufficient RAM to run llama3.1:8b locally.
  A hook is left at the end of _call_groq_with_retry() for future integration.
  See README.md "Known Limitations" for context.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import chromadb
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from rank_bm25 import BM25Okapi

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings

logger = logging.getLogger(__name__)

# ── Re-use singleton model from IngestAgent ───────────────────────────────────
# Import lazily to avoid circular import at module level.


def _get_embedding_model() -> Any:
    from app.agents.ingest_agent import get_embedding_model

    return get_embedding_model()


def _get_chroma_client() -> chromadb.ClientAPI:
    from app.agents.ingest_agent import get_chroma_client

    return get_chroma_client()


# ── BM25 in-memory cache ──────────────────────────────────────────────────────
# Key:   collection name
# Value: (BM25Okapi index, list[chunk_id], list[chunk_text])


@dataclass
class _BM25Entry:
    index: BM25Okapi
    ids: list[str]
    texts: list[str]


_bm25_cache: dict[str, _BM25Entry] = {}
_bm25_lock = threading.Lock()


def invalidate_bm25_cache(collection_name: str) -> None:
    """Remove a collection's BM25 cache. Called by IngestAgent after upsert."""
    with _bm25_lock:
        _bm25_cache.pop(collection_name, None)
    logger.debug("BM25 cache invalidated for collection: %s", collection_name)


def _get_or_build_bm25(collection_name: str, collection: chromadb.Collection) -> _BM25Entry | None:
    """Return cached BM25 entry or build a new one from all ChromaDB docs."""
    with _bm25_lock:
        if collection_name in _bm25_cache:
            return _bm25_cache[collection_name]

    # Fetch all documents — done outside the lock to avoid blocking other threads
    results = collection.get(include=["documents"])
    ids: list[str] = results.get("ids") or []
    texts: list[str] = results.get("documents") or []

    if not texts:
        return None

    tokenized = [doc.lower().split() for doc in texts]
    entry = _BM25Entry(index=BM25Okapi(tokenized), ids=ids, texts=texts)

    with _bm25_lock:
        _bm25_cache[collection_name] = entry

    logger.debug("BM25 index built for '%s': %d documents", collection_name, len(texts))
    return entry


# ── Result data structures ────────────────────────────────────────────────────


@dataclass
class ChunkResult:
    chunk_id: str
    text: str
    filename: str
    page: int
    category: str
    doc_id: int | None = None
    vector_score: float | None = None  # 1 - cosine_distance (higher = more similar)
    bm25_score: float | None = None


@dataclass
class QueryResult:
    answer: str
    sources: list[dict] = field(default_factory=list)  # [{"filename":..., "page":...}]
    confidence_score: float | None = None  # 0-100
    retrieved_chunks: list[dict] = field(default_factory=list)


# ── Groq LLM call with retry ──────────────────────────────────────────────────

_RAG_SYSTEM_PROMPT = """\
You are an expert industrial maintenance assistant.
Answer the user's question ONLY based on the context chunks provided below.
For EVERY claim you make, cite its source using the format [Source: <filename>, page <N>].
If the context does not contain sufficient information to answer, say:
  "I could not find sufficient information in the indexed documents to answer this question."
Do NOT invent or hallucinate any information not present in the context.

--- CONTEXT BEGIN ---
{context}
--- CONTEXT END ---
"""


@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)
def _call_groq_with_retry(context: str, query: str) -> str:
    """
    Call the Groq LLM with the grounded context and user query.
    Retries up to 3 times with exponential backoff on any exception.

    # OLLAMA_FALLBACK_HOOK:
    # To add an Ollama fallback here in a future phase:
    #   if settings.OLLAMA_ENABLED:
    #       from langchain_community.llms import Ollama
    #       llm = Ollama(base_url=settings.OLLAMA_BASE_URL, model=settings.OLLAMA_MODEL)
    #       return llm.invoke(prompt)
    # Requires Ollama server running locally with llama3.1:8b pulled.
    # See README "Known Limitations" for why this is disabled in Phase 2.
    """
    if not settings.GROQ_API_KEY:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Please add it to your .env file. "
            "Get a free key at https://console.groq.com"
        )

    llm = ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model_name=settings.GROQ_MODEL,
        temperature=0.1,
        max_tokens=1500,
        timeout=30,
    )

    messages = [
        SystemMessage(content=_RAG_SYSTEM_PROMPT.format(context=context)),
        HumanMessage(content=query),
    ]
    response = llm.invoke(messages)
    return str(response.content)


# ── Context builder ───────────────────────────────────────────────────────────


def _build_context(chunks: list[ChunkResult]) -> str:
    """
    Assemble the retrieved chunks into a numbered context string.
    Each chunk is labelled with its source so the LLM can cite it.
    """
    parts = []
    for i, chunk in enumerate(chunks, start=1):
        header = f"[Chunk {i} | Source: {chunk.filename}, page {chunk.page}]"
        parts.append(f"{header}\n{chunk.text}")
    return "\n\n".join(parts)


def _extract_sources(chunks: list[ChunkResult]) -> list[dict]:
    """Deduplicate and return (filename, page) source citations."""
    seen: set[tuple[str, int]] = set()
    sources = []
    for c in chunks:
        key = (c.filename, c.page)
        if key not in seen:
            seen.add(key)
            sources.append({"filename": c.filename, "page": c.page, "category": c.category})
    return sources


def _compute_confidence(top_vector_score: float | None) -> float | None:
    """
    Convert the top cosine similarity distance to a 0-100 confidence score.
    ChromaDB with hnsw:space=cosine returns distances in [0, 1] where 0 = identical.
    confidence = (1 - distance) * 100
    """
    if top_vector_score is None:
        return None
    return round(max(0.0, min(100.0, (1.0 - top_vector_score) * 100)), 1)


# ── Main query function ───────────────────────────────────────────────────────


async def run_query(
    query: str,
    chroma_client: chromadb.ClientAPI | None = None,
    model: SentenceTransformer | None = None,
) -> QueryResult:
    """
    Execute the full hybrid RAG pipeline for a user query.

    Args:
        query:        User's natural-language question.
        chroma_client: Override ChromaDB client (uses module singleton if None).
        model:        Override embedding model (uses module singleton if None).

    Returns:
        QueryResult with answer, sources, and confidence_score.
    """
    client = chroma_client or _get_chroma_client()
    embed_model = model or _get_embedding_model()

    # 1. Embed the query
    query_embedding: list[float] = embed_model.encode(query, normalize_embeddings=True).tolist()

    # 2. List all available collections
    try:
        all_collections = client.list_collections()
    except Exception as exc:
        logger.warning("Could not list ChromaDB collections: %s", exc)
        all_collections = []

    if not all_collections:
        logger.warning("No ChromaDB collections found — returning empty result.")
        return QueryResult(
            answer="No documents have been indexed yet. Please upload documents first.",
            sources=[],
            confidence_score=None,
        )

    top_vector_distance: float | None = None
    merged_chunks: dict[str, ChunkResult] = {}  # key: chunk_id

    # 3. Query each collection for vector + BM25 results
    for coll_info in all_collections:
        coll_name = coll_info.name
        try:
            collection = client.get_collection(coll_name)
        except Exception:
            continue

        # ── Vector search ──────────────────────────────────────────────────
        try:
            vec_results = collection.query(
                query_embeddings=[query_embedding],
                n_results=min(settings.VECTOR_TOP_K, collection.count() or 1),
                include=["documents", "metadatas", "distances"],
            )
            ids_list = vec_results.get("ids", [[]])[0]
            docs_list = vec_results.get("documents", [[]])[0]
            metas_list = vec_results.get("metadatas", [[]])[0]
            dists_list = vec_results.get("distances", [[]])[0]

            for chunk_id, text, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
                meta = meta or {}
                similarity = 1.0 - float(dist)  # convert cosine distance to similarity
                if top_vector_distance is None or dist < top_vector_distance:
                    top_vector_distance = dist

                key = f"{coll_name}_{chunk_id}"
                if key in merged_chunks:
                    merged_chunks[key].vector_score = similarity
                else:
                    merged_chunks[key] = ChunkResult(
                        chunk_id=chunk_id,
                        text=text or "",
                        filename=meta.get("filename", "unknown"),
                        page=int(meta.get("page", 1)),
                        category=meta.get("category", "general"),
                        doc_id=meta.get("doc_id"),
                        vector_score=similarity,
                    )
        except Exception as exc:
            logger.warning("Vector search failed for collection '%s': %s", coll_name, exc)

        # ── BM25 search ────────────────────────────────────────────────────
        try:
            bm25_entry = _get_or_build_bm25(coll_name, collection)
            if bm25_entry and bm25_entry.texts:
                tokenized_query = query.lower().split()
                scores = bm25_entry.index.get_scores(tokenized_query)
                top_k = min(settings.BM25_TOP_K, len(scores))
                top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[
                    :top_k
                ]

                for idx in top_indices:
                    if scores[idx] <= 0:
                        continue  # skip zero-score BM25 hits
                    chunk_id = bm25_entry.ids[idx]
                    bm25_score = float(scores[idx])

                    key = f"{coll_name}_{chunk_id}"
                    if key in merged_chunks:
                        merged_chunks[key].bm25_score = bm25_score
                    else:
                        # Chunk not in vector results — fetch metadata from collection
                        try:
                            fetched = collection.get(
                                ids=[chunk_id], include=["documents", "metadatas"]
                            )
                            f_doc = (fetched.get("documents") or [""])[0]
                            f_meta = ((fetched.get("metadatas") or [{}])[0]) or {}
                        except Exception:
                            f_doc = bm25_entry.texts[idx]
                            f_meta = {}
                        merged_chunks[key] = ChunkResult(
                            chunk_id=chunk_id,
                            text=f_doc,
                            filename=f_meta.get("filename", "unknown"),
                            page=int(f_meta.get("page", 1)),
                            category=f_meta.get("category", "general"),
                            doc_id=f_meta.get("doc_id"),
                            bm25_score=bm25_score,
                        )
        except Exception as exc:
            logger.warning("BM25 search failed for collection '%s': %s", coll_name, exc)

    if not merged_chunks:
        return QueryResult(
            answer="I could not find relevant information in the indexed documents for your query.",
            sources=[],
            confidence_score=None,
        )

    # 4. Rank merged results: prioritize chunks with both scores, then vector, then BM25
    def _rank_score(c: ChunkResult) -> float:
        v = c.vector_score or 0.0
        b = min(c.bm25_score or 0.0, 10.0) / 10.0  # normalise BM25 to [0,1]
        return (v * 0.7) + (b * 0.3)

    ranked = sorted(merged_chunks.values(), key=_rank_score, reverse=True)
    # Use top 8 chunks for context (balance between coverage and prompt length)
    top_chunks = ranked[:8]

    # 5. Build context and call Groq
    context = _build_context(top_chunks)
    logger.info("Calling Groq with %d context chunks for query: %.80s…", len(top_chunks), query)

    try:
        answer = _call_groq_with_retry(context=context, query=query)
    except Exception as exc:
        logger.error("Groq call failed after retries: %s", exc)
        answer = (
            f"⚠ The language model could not be reached after 3 attempts. "
            f"Please check your GROQ_API_KEY and try again. (Error: {exc})"
        )

    # 6. Assemble result
    return QueryResult(
        answer=answer,
        sources=_extract_sources(top_chunks),
        confidence_score=_compute_confidence(top_vector_distance),
        retrieved_chunks=[
            {
                "text": c.text,
                "filename": c.filename,
                "page": c.page,
                "category": c.category,
                "doc_id": c.doc_id,
            }
            for c in top_chunks
        ],
    )


# ── LangGraph node shim (for future supervisor wiring) ───────────────────────


def query_node(state: dict) -> dict:
    """
    LangGraph node wrapper around run_query().
    Supervisor calls this node; result is merged back into shared state.
    """
    import asyncio

    result: QueryResult = asyncio.run(run_query(state.get("query", "")))
    state["answer"] = result.answer
    state["sources"] = result.sources
    state["confidence_score"] = result.confidence_score
    return state
