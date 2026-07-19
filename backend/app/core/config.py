"""
Application configuration — reads from environment variables / .env file.
All secrets must be provided via env vars; defaults are for local dev only.
"""

import time
from pydantic_settings import BaseSettings, SettingsConfigDict

START_TIME = time.time()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── App ──────────────────────────────────────────────────────────────────
    APP_NAME: str = "Expert Knowledge Copilot"
    DEBUG: bool = False

    # ── Test mode (set to True in pytest conftest) ────────────────────────────
    # When True, the app uses SQLite and a ChromaDB EphemeralClient
    TESTING: bool = False

    # ── Security / JWT & Admin ────────────────────────────────────────────────
    JWT_SECRET: str = "CHANGE_ME_IN_PRODUCTION"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = "admin123"

    # ── Database ─────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://ekuser:ekpassword@localhost:5432/ekdb"

    # ── Redis / Celery ────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── ChromaDB ─────────────────────────────────────────────────────────────
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8001
    CHROMA_COLLECTION: str = "industrial_docs"

    # ── LLM — Groq (primary, free tier) ──────────────────────────────────────
    # Sign up at https://console.groq.com for a free API key.
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # ── LLM — Ollama (local fallback — DISABLED in Phase 2) ──────────────────
    # Ollama fallback is disabled due to RAM constraints on the dev machine.
    # See README.md "Known Limitations" for details.
    # To re-enable: set OLLAMA_ENABLED=True and implement OllamaLLM in query_agent.py.
    OLLAMA_ENABLED: bool = False
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1:8b"

    # ── Embeddings ───────────────────────────────────────────────────────────
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # ── RAG tuning ───────────────────────────────────────────────────────────
    VECTOR_TOP_K: int = 5
    BM25_TOP_K: int = 5
    CHUNK_SIZE: int = 2000  # characters (~500 tokens at 4 chars/token)
    CHUNK_OVERLAP: int = 200  # characters (~50 tokens)

    # ── CORS ─────────────────────────────────────────────────────────────────
    FRONTEND_ORIGIN: str = "http://localhost:3000"


settings = Settings()
