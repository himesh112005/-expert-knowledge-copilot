import sys
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api.routers import api_router
from app.core.config import settings
from app.core.database import Base, AsyncSessionLocal, engine
from app.core.security import get_password_hash
from app.models import User, Document, ChatLog, Feedback, ConflictFlag, Report


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize tables if not existing
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        print(f"Database initialization notice: {e}")

    # Seed default admin & demo users if missing
    try:
        async with AsyncSessionLocal() as db:
            admin_email = settings.ADMIN_EMAIL
            res = await db.execute(select(User).where(User.email == admin_email))
            if not res.scalars().first():
                db.add(
                    User(
                        email=admin_email,
                        hashed_password=get_password_hash(settings.ADMIN_PASSWORD),
                        role="admin",
                    )
                )
                # Also seed manager, safety officer, tech demo users
                demo_users = [
                    ("manager@example.com", "plant_manager"),
                    ("safety@example.com", "safety_officer"),
                    ("tech@example.com", "technician"),
                ]
                for email, role in demo_users:
                    db.add(
                        User(
                            email=email,
                            hashed_password=get_password_hash("admin123"),
                            role=role,
                        )
                    )
                await db.commit()
                print("Seeded default admin and demo user accounts successfully.")
    except Exception as e:
        print(f"Demo user seed notice: {e}")

    yield


app = FastAPI(
    title="Expert Knowledge Copilot API",
    description="Maintenance Intelligence Platform — RAG + Multi-Agent System",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(api_router)


# ── Health endpoint ───────────────────────────────────────────────────────────
@app.get("/health", tags=["Health"])
async def health_check() -> dict:
    """Liveness probe used by Docker Compose and load-balancers."""
    return {"status": "ok", "service": "expert-knowledge-copilot-api"}
