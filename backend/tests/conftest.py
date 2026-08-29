"""
Pytest fixtures for integration tests.

Uses:
  - SQLite in-memory (aiosqlite) instead of PostgreSQL — real DB, zero infra.
  - ChromaDB EphemeralClient — real vector store, zero infra.
  - Mocked embedding model (FakeEmbeddingModel) — returns deterministic vectors.
    Real embedding model loading (SentenceTransformer('all-MiniLM-L6-v2')) should only
    happen in the actual running FastAPI app (via Docker container / production path),
    never in the local pytest suite due to local dev machine RAM constraints (~1.5GB free RAM).
  - Mocked Groq API — avoids live API calls in CI (no GROQ_API_KEY required).
  - Real JWT tokens for auth-protected endpoints.
"""

from __future__ import annotations

import os
from unittest.mock import patch

import numpy as np
import pytest
import pytest_asyncio

# ── Point app at SQLite BEFORE importing anything from app ────────────────────
# Must happen before any SQLAlchemy engine is created.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_ek.db"
os.environ["TESTING"] = "true"
os.environ["GROQ_API_KEY"] = "test-key-not-real"

import chromadb
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models import User

# Force settings to use SQLite and ephemeral ChromaDB
settings.DATABASE_URL = "sqlite+aiosqlite:///./test_ek.db"
settings.TESTING = True

# ── Test database ─────────────────────────────────────────────────────────────
TEST_DB_URL = "sqlite+aiosqlite:///./test_ek.db"


class FakeEmbeddingModel:
    """
    Mock embedding model for pytest suite.
    Real embedding model loading (SentenceTransformer('all-MiniLM-L6-v2')) should only happen
    in the actual running FastAPI app (via Docker container / production path), never in
    the local pytest suite due to local dev machine RAM constraints (~1.5GB free RAM).
    """

    def encode(self, texts, normalize_embeddings=True, **kwargs):
        np.random.seed(42)
        if isinstance(texts, str):
            return np.random.rand(384).astype(np.float32)
        return np.random.rand(len(texts), 384).astype(np.float32)


def default_mock_groq(system_prompt: str, user_message: str, max_tokens: int = 1500, temperature: float = 0.1) -> str:
    if "intent classifier" in system_prompt.lower():
        return "lookup"
    if "fact-checking" in system_prompt.lower() or "supported" in system_prompt.lower():
        return '{"verdicts": [{"sentence": "Verified.", "verdict": "SUPPORTED", "reason": "Verified."}]}'
    if "root-cause" in system_prompt.lower() or "senior industrial maintenance" in system_prompt.lower():
        return "## Symptom\nTest symptom.\n\n## Likely Cause(s)\nTest cause.\n\n## Supporting Evidence\n[Source: test.txt, page 1]\n\n## Recommended Fix\n1. Action step."
    if "checklist" in system_prompt.lower():
        return '["Step 1", "Step 2", "Step 3"]'
    if "compliance" in system_prompt.lower():
        return '{"covered_steps": ["Step 1"], "missing_steps": ["Step 2"], "summary": "Audit completed."}'
    if "conflict" in system_prompt.lower() or "contradicting" in system_prompt.lower():
        return '{"conflict_detected": false, "description": ""}'
    return "Mock LLM response. [Source: test.txt, page 1]"


@pytest.fixture(scope="session", autouse=True)
def mock_embedding_model():
    """Ensure no real embedding model or live Groq call is made during default test suite runs."""
    fake_model = FakeEmbeddingModel()
    with (
        patch("app.agents.ingest_agent.get_embedding_model", return_value=fake_model),
        patch("app.agents.query_agent._get_embedding_model", return_value=fake_model),
        patch("app.core.llm._invoke_with_fallback", side_effect=default_mock_groq),
    ):
        yield fake_model


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


from sqlalchemy import event

@pytest_asyncio.fixture(scope="session")
async def db_engine():
    """Create tables once for the whole test session."""
    engine = create_async_engine(
        TEST_DB_URL,
        echo=False,
        connect_args={"timeout": 30},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    async with engine.begin() as conn:
        # SQLite-safe: drop all first to start clean
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
    # Remove test DB file safely on Windows
    try:
        if os.path.exists("./test_ek.db"):
            os.remove("./test_ek.db")
    except PermissionError:
        pass


@pytest_asyncio.fixture(scope="session")
async def test_user(db_engine):
    """Create and persist a test user for the whole session."""
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with session_factory() as session:
        user = User(
            email="test@example.com",
            hashed_password=get_password_hash("testpassword"),
            role="engineer",
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.fixture(scope="session")
def auth_token(test_user) -> str:
    """JWT token for the test user."""
    return create_access_token(subject=str(test_user.id))


@pytest.fixture(scope="session")
def auth_headers(auth_token) -> dict[str, str]:
    """Authorization header dict."""
    return {"Authorization": f"Bearer {auth_token}"}


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine) -> AsyncSession:
    """Per-test async DB session with automatic rollback for isolation."""
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture(scope="session")
def ephemeral_chroma() -> chromadb.ClientAPI:
    """In-memory ChromaDB client shared for the test session."""
    return chromadb.EphemeralClient()


@pytest_asyncio.fixture(scope="function")
async def client(db_engine, test_user) -> AsyncClient:
    """
    AsyncClient with:
      - get_db overridden to use SQLite test engine
      - get_current_user overridden to return test_user (auth bypassed at HTTP layer)
    """
    from app.core.security import get_current_user

    # Session factory for this client
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    async def override_get_current_user():
        return test_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
