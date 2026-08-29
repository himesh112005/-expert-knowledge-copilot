# Expert Knowledge Copilot & Maintenance Intelligence Platform

[![CI — Lint & Test](https://github.com/industrial-knowledge-project/expert-knowledge-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/industrial-knowledge-project/expert-knowledge-copilot/actions/workflows/ci.yml)

> **ET AI Hackathon 2026 — Problem Statement #8: Industrial Knowledge Intelligence**
> 100% free / open-source stack · No paid APIs (Groq free tier only)

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                          User / Browser                         │
└────────────────────────────┬────────────────────────────────────┘
                             │ HTTP / WebSocket
┌────────────────────────────▼────────────────────────────────────┐
│              Next.js 14 Frontend  (port 3000)                   │
│   Chat UI  ·  Admin Dashboard  ·  Document Upload Portal        │
└────────────────────────────┬────────────────────────────────────┘
                             │ REST /api/*
┌────────────────────────────▼────────────────────────────────────┐
│              FastAPI Backend  (port 8000)                        │
│  /api/chat  /api/upload  /api/auth  /api/admin                   │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │               LangGraph Multi-Agent System               │   │
│  │                                                          │   │
│  │  Supervisor ──► QueryAgent ──► GuardrailAgent           │   │
│  │      │                                                   │   │
│  │      ├──► IngestAgent ──► KnowledgeGraphAgent           │   │
│  │      ├──► RCAAgent ──► ChecklistGeneratorAgent          │   │
│  │      ├──► TrendAgent  (Prophet forecasting)             │   │
│  │      ├──► ComplianceAgent                               │   │
│  │      └──► ConflictDetectorAgent                         │   │
│  └─────────────────────────────────────────────────────────┘   │
└──────┬──────────────┬──────────────┬──────────────┬────────────┘
       │              │              │              │
 ┌─────▼─────┐  ┌─────▼─────┐  ┌───▼──────┐  ┌───▼──────┐
 │ PostgreSQL│  │ ChromaDB  │  │  Redis   │  │  Groq /  │
 │ (port5432)│  │ (port8001)│  │(port6379)│  │  Ollama  │
 └───────────┘  └───────────┘  └──────────┘  └──────────┘
                                     │
                              ┌──────▼──────┐
                              │Celery Worker│
                              │(background) │
                              └─────────────┘
```

### Agent Responsibilities

| Agent | Responsibility |
|---|---|
| **SupervisorAgent** | Classifies query intent; routes to specialist agents |
| **IngestAgent** | Parses → chunks → embeds → upserts docs to ChromaDB |
| **QueryAgent** | Hybrid retrieval (dense + BM25) + Groq/Ollama LLM generation |
| **RCAAgent** | Builds 6M Ishikawa root-cause narratives |
| **TrendAgent** | Prophet-based failure forecasting per equipment |
| **KnowledgeGraphAgent** | spaCy NER → NetworkX entity/relationship graph |
| **ConflictDetectorAgent** | Flags contradicting specs across documents |
| **ComplianceAgent** | Checks SOPs against ISO/OSHA/IEC checklists |
| **GuardrailAgent** | Claim-level entailment check before releasing answers |
| **ChecklistGeneratorAgent** | Drafts structured post-RCA inspection checklists |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 14, React 18, Tailwind CSS, shadcn/ui |
| Backend | FastAPI 0.111, Uvicorn, Pydantic v2 |
| Auth | JWT (python-jose) + OAuth2PasswordBearer + bcrypt |
| Task Queue | Celery 5 + Redis 7 |
| Relational DB | PostgreSQL 16 |
| Vector Store | ChromaDB |
| Knowledge Graph | NetworkX + spaCy |
| LLM (primary) | Groq API — `llama-3.3-70b-versatile` |
| LLM (fallback) | Ollama — `llama3.1:8b` (local) |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Agents | LangGraph + LangChain |
| Forecasting | Prophet |
| CI | GitHub Actions (ruff + black + pytest) |
| Containers | Docker + Docker Compose |

---

## Quick Start (Docker Compose)

### Prerequisites
- Docker ≥ 24 and Docker Compose ≥ 2.20 installed
- A free [Groq API key](https://console.groq.com) (optional for Phase 1 stub)

### 1. Clone & configure

```bash
git clone <your-repo-url>
cd industrial-knowledge-projet

cp .env.example .env
# Edit .env — at minimum set JWT_SECRET and GROQ_API_KEY
```

### 2. Spin up all services

```bash
docker compose up --build
```

This single command starts:
- **PostgreSQL** on port `5432`
- **Redis** on port `6379`
- **ChromaDB** on port `8001`
- **FastAPI backend** on port `8000` (with hot-reload)
- **Celery worker** (connected to Redis broker)
- **Next.js frontend** on port `3000`

### 3. Access the app

| Service | URL |
|---|---|
| Chat UI | http://localhost:3000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| API Docs (ReDoc) | http://localhost:8000/redoc |
| Health check | http://localhost:8000/health |
| ChromaDB | http://localhost:8001/api/v1/heartbeat |

---

## Required Environment Variables

| Variable | Required | Description |
|---|---|---|
| `JWT_SECRET` | **YES** | Secret key for signing JWT tokens. Use a long random string in production. |
| `GROQ_API_KEY` | YES (Phase 2) | Free Groq API key from https://console.groq.com |
| `DATABASE_URL` | **YES** | PostgreSQL async connection URL (`postgresql+asyncpg://...`) |
| `REDIS_URL` | **YES** | Redis connection URL (`redis://...`) |
| `POSTGRES_USER` | YES | PostgreSQL username (default: `ekuser`) |
| `POSTGRES_PASSWORD` | YES | PostgreSQL password (default: `ekpassword`) |
| `POSTGRES_DB` | YES | PostgreSQL database name (default: `ekdb`) |
| `CHROMA_HOST` | No | ChromaDB host (default: `chromadb` inside Docker) |
| `OLLAMA_BASE_URL` | No | Ollama server URL for local LLM fallback |
| `NEXT_PUBLIC_API_URL` | No | Backend URL visible to the browser (default: `http://localhost:8000`) |

---

## Clean Startup Sequence (Local 3-Terminal Run)

Run in three separate terminal windows in this exact order:

### Terminal 1 — Kill anything squatting on port 3000 (do this first):
```powershell
netstat -ano | findstr :3000
```
Note the PID in the last column, then terminate it:
```powershell
taskkill /PID <that_number> /F
```
*(Skip this step if nothing shows up.)*

### Terminal 2 — Backend:
```powershell
cd "C:\Users\user\Downloads\industrial knowledge projet\backend"
uvicorn app.main:app --reload --port 8001
```
Wait for `Application startup complete` before moving on.

### Terminal 3 — Frontend:
```powershell
cd "C:\Users\user\Downloads\industrial knowledge projet\frontend"
npm run dev
```
Confirm it outputs `Local: http://localhost:3000` (not `3001` — that's why we freed the port first).

Then open: **[http://localhost:3000](http://localhost:3000)**

---

## Live Demo Flow & Presentation Script

1. **Log in with Admin Account**:
   - **Email**: `admin@example.com`
   - **Password**: `admin123`
2. **Technical Lookup & Conflict Detection**:
   - Ask a lookup question first (e.g., pump/valve grease specs): *"What are the grease specifications and lubrication intervals for pump assemblies?"*
   - Demonstrates hybrid vector/BM25 citation retrieval and flags the contradiction detected between `memo_v1` and `memo_v2`.
3. **Root Cause Analysis & Checklist Generator**:
   - Follow with an RCA query: *"Pump #3 experienced a sudden thermal trip following a 15% pressure surge. Perform a Root Cause Analysis and generate an inspection checklist."*
   - Demonstrates the Ishikawa 6M root cause breakdown and auto-generated actionable inspection checklist.
4. **Admin Panel → System Health & Telemetry**:
   - Navigate to **Admin Panel → System Health / Monitor** (`/admin/monitor` or `/admin/dashboard`) to present live database metrics, ChromaDB chunk telemetry, and broker health.

---

## Development & Testing

### Backend Unit & Integration Tests
```bash
cd backend
pytest --tb=short
```

### Lint / format

```bash
ruff check .
black .
```

### RAG Evaluation & Experiment Tracking (MLflow + Ragas)

Run golden dataset evaluations against the RAG pipeline (`backend/app/data/golden_questions.json`) to compute faithfulness, answer relevance, and context precision:

```bash
docker compose exec backend python scripts/run_ragas_eval.py --output eval_results.json
```

Evaluation runs are automatically tracked in `./mlruns/` using local file-based MLflow tracking. To view past evaluation experiments locally:

```bash
pip install mlflow
mlflow ui --backend-store-uri ./mlruns --port 5000
```
Then open `http://localhost:5000` in your browser.

---

## Repo Structure

```
.
├── .github/
│   └── workflows/
│       └── ci.yml              # Ruff + pytest + TS type-check
├── backend/
│   ├── app/
│   │   ├── agents/             # LangGraph agent stubs (10 agents)
│   │   ├── api/
│   │   │   └── routes/         # FastAPI routers: auth, chat, upload, admin
│   │   ├── core/               # config, database, security, celery
│   │   ├── models/             # SQLAlchemy ORM models
│   │   └── schemas/            # Pydantic request/response schemas
│   ├── tests/
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                # Next.js App Router pages
│   │   └── lib/                # Utility functions
│   ├── Dockerfile
│   ├── package.json
│   ├── tailwind.config.js
│   └── tsconfig.json
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

---

## Production Deployment & Live Demo Guide

### Live Demo & Hosted Deployment URLs

| Environment | Service | Live URL | Description |
|---|---|---|---|
| **Hosted (Production)** | Frontend App | https://ek-copilot-frontend.vercel.app | Next.js 14 web application hosted on Vercel Free Tier |
| **Hosted (Production)** | Backend API Gateway | https://ek-copilot-backend.onrender.com | FastAPI gateway & multi-agent orchestrator hosted on Render Blueprint |
| **Hosted (Production)** | API Documentation | https://ek-copilot-backend.onrender.com/docs | Interactive Swagger/OpenAPI documentation |
| **Local Docker Stack** | Frontend App | http://localhost:3000 | Local Next.js container (`ek_frontend`) |
| **Local Docker Stack** | Backend API Gateway | http://localhost:8000 | Local FastAPI container (`ek_backend`) |

### Live Demo Architecture & Simulation Script
- **Full Architecture Blueprint**: See [`architecture_diagram.md`](./architecture_diagram.md) for the 1-page Mermaid diagram detailing all 13 specialized agents, the LangGraph Supervisor, API Gateway security guards, Celery async workers, and the persistent data layer.
- **Scripted Incident Simulation**: See [`demo_script.md`](./demo_script.md) for a step-by-step 7-query presentation script designed for live demos, showcasing citation retrieval, root cause analysis, automated field checklists, compliance audits, contradiction sweeps, knowledge graph topology, and live role-switching.

### Hosted Production Deployment Steps

#### 1. Frontend Deployment (Vercel — Free Tier)
1. Push your repository to GitHub.
2. Import the project in [Vercel](https://vercel.com/) and select the `frontend/` directory as the Root Directory.
3. Vercel will automatically detect [`vercel.json`](./vercel.json) and `Next.js`.
4. Set Environment Variables:
   - `NEXT_PUBLIC_API_URL`: `https://ek-copilot-backend.onrender.com` (or your custom Render/Railway URL)
5. Deploy and verify live connectivity at `https://ek-copilot-frontend.vercel.app`.

#### 2. Backend & Worker Deployment (Render Blueprint / Railway — Free Tier)
1. In [Render Blueprint](https://render.com/), select **New Blueprint Instance** and connect your GitHub repository containing [`render.yaml`](./render.yaml).
2. Render automatically provisions the complete microservice infrastructure:
   - Managed PostgreSQL database (`ek-postgres`)
   - Redis cache & broker (`ek-redis`)
   - ChromaDB vector service (`ek-chromadb`)
   - Celery background worker (`ek-celery-worker`)
   - FastAPI web service (`ek-backend`)
3. In the Render environment settings for `ek-backend` and `ek-celery-worker`, supply your `GROQ_API_KEY`.
4. Ensure `FRONTEND_ORIGIN` is set to `https://ek-copilot-frontend.vercel.app` so CORS headers allow frontend API requests.

### Live Demo Seeded Accounts (Confirmed Working Locally & Hosted)
Whenever the containerized backend starts (`entrypoint.sh`), [`seed_admin.py`](./backend/scripts/seed_admin.py) automatically runs Alembic migrations and seeds 4 distinct RBAC accounts with default password `admin123`:
- **👑 System Admin** (`admin@example.com` / `admin123`): Full access across all chat, dashboard, document, and user management features (`/admin/*`).
- **🏭 Plant Manager** (`manager@example.com` / `admin123`): Access to Chat, Dashboard Overview, Reports, Agent Monitor, and Conflict Logs.
- **🛡️ Safety Officer** (`safety@example.com` / `admin123`): Access to Chat, Dashboard Overview, Reports, Agent Monitor, and Conflict Logs.
- **🔧 Field Technician** (`tech@example.com` / `admin123`): Restricted strictly to the main Chat interface (`/admin/*` navigation returns **🚫 Access Restricted**).

---

## Roadmap & Completion Status

- **Phase 1** — Repo scaffold, DB models, API stubs, Docker Compose, CI ✅
- **Phase 2** — IngestAgent (PDF/DOCX → ChromaDB) + QueryAgent (hybrid BM25+vector → Groq) + Alembic auto-migrations + Auth enforcement ✅
- **Phase 3** — RCAAgent, TrendAgent (Prophet), KnowledgeGraphAgent (spaCy + NetworkX) ✅
- **Phase 4** — ConflictDetectorAgent, ComplianceAgent, ChecklistGeneratorAgent ✅
- **Phase 5** — GuardrailAgent, confidence scoring, feedback loop fine-tuning, automated Ragas evaluation ✅
- **Phase 6** — Admin dashboard, document management UI, PDF export, system health monitoring, and 4-role RBAC hierarchy ✅

---

## Known Limitations

### Ollama Local Fallback — Disabled by Default
The Ollama local LLM fallback (`llama3.1:8b`) is disabled by default to conserve RAM on standard development machines when running alongside PostgreSQL, Redis, and ChromaDB.
- **Current behaviour**: Groq (`llama-3.3-70b-versatile`) serves as the primary high-speed intelligence engine.
- **Re-enabling**: Set `OLLAMA_ENABLED=true` in `.env` and configure `OLLAMA_BASE_URL` to point to your local or remote Ollama server.

### ChromaDB `document_ids` Column
`ConflictFlag.document_ids` is stored as JSON text (not a PostgreSQL `ARRAY`) to ensure dual compatibility between local SQLite testing engines and production PostgreSQL instances.

---

## License

MIT — open-source, free to use.

