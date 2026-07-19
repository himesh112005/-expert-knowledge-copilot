# System Architecture — Expert Knowledge Copilot

This document provides the complete, one-page technical architecture blueprint for the **Expert Knowledge Copilot & Maintenance Intelligence Platform**, visualizing the role-based access hierarchy, multi-agent orchestration layer, asynchronous worker pipelines, and persistent data storage infrastructure.

---

## Complete Multi-Agent & RBAC Architecture Diagram

```mermaid
flowchart TB
    %% ── User & RBAC Layer ──────────────────────────────────────────────────
    subgraph Users ["User & Role-Based Access Control (RBAC) Layer"]
        AdminUser["👑 Admin<br/>(Full Access + Users/Docs)"]
        ManagerUser["🏭 Plant Manager<br/>(Dashboard, Reports, Logs)"]
        SafetyUser["🛡️ Safety Officer<br/>(Compliance & Conflicts)"]
        TechUser["🔧 Technician<br/>(Chat Interface Only)"]
    end

    %% ── Frontend Web Layer ────────────────────────────────────────────────
    subgraph Frontend ["Next.js 14 Web Application (Port 3000)"]
        UI_Chat["💬 Main Copilot Chat UI"]
        UI_Dash["📊 Admin Dashboard & System Health"]
        UI_Docs["📂 Document & Index Management"]
        UI_Users["👥 User & Role Management Table"]
        UI_Monitor["🔬 Agent Trace & Review Queue"]
    end

    AdminUser & ManagerUser & SafetyUser & TechUser -->|JWT Bearer Auth| Frontend

    %% ── API Gateway & Security Layer ─────────────────────────────────────
    subgraph Gateway ["FastAPI API Gateway (Port 8000)"]
        AuthMiddleware["Security & Role Guard<br/>(require_admin / require_admin_or_manager)"]
        RouterChat["/api/chat Routes"]
        RouterAdmin["/api/admin Routes"]
        RouterUpload["/api/upload Routes"]
        RouterVoice["/api/voice Routes"]
    end

    Frontend -->|REST / JSON| AuthMiddleware
    AuthMiddleware --> RouterChat & RouterAdmin & RouterUpload & RouterVoice

    %% ── Supervisor Orchestration Layer ───────────────────────────────────
    subgraph Orchestrator ["Supervisor Orchestration Layer (LangGraph State Machine)"]
        Supervisor["🧠 Supervisor Agent<br/>(Intent Routing, Trace Logging, Error Tracking)"]
    end

    RouterChat --> Supervisor

    %% ── 13 Specialized Agents ─────────────────────────────────────────────
    subgraph Agents ["13 Specialized Agent Layer"]
        direction TB
        A1["1️⃣ Query Agent<br/>(Hybrid BM25 + Vector Retrieval)"]
        A2["2️⃣ Ingest Agent<br/>(DocX/PDF Parse, Chunk, Embed)"]
        A3["3️⃣ Conflict Detector Agent<br/>(Contradiction Sweeping)"]
        A4["4️⃣ Compliance Agent<br/>(ISO/OSHA Audit & Gap Flagging)"]
        A5["5️⃣ Checklist Generator Agent<br/>(Structured Field Checklists)"]
        A6["6️⃣ Report Generator Agent<br/>(PDF Executive Reports)"]
        A7["7️⃣ Knowledge Graph Agent<br/>(Equipment/Failure Topology)"]
        A8["8️⃣ Voice Transcription Agent<br/>(Whisper Audio Processing)"]
        A9["9️⃣ Trend & Forecasting Agent<br/>(Time-Series Maintenance Prediction)"]
        A10["🔟 System Health Monitor<br/>(Storage Footprint & Container Status)"]
        A11["1️⃣1️⃣ Retrieval Evaluator<br/>(Confidence Score & Relevance Grading)"]
        A12["1️⃣2️⃣ Review Queue Manager<br/>(Low-Confidence & Thumbs-Down Triage)"]
        A13["1️⃣3️⃣ Document Lifecycle Manager<br/>(BM25 Invalidation & Reprocessing)"]
    end

    Supervisor -->|Delegate Intent| A1 & A3 & A4 & A5 & A6 & A7 & A9
    RouterUpload -->|Trigger Ingestion| A2 & A13
    RouterVoice -->|Transcribe Audio| A8
    RouterAdmin -->|Query Telemetry| A10 & A12
    A1 -->|Grade Output| A11

    %% ── Asynchronous Worker Layer ─────────────────────────────────────────
    subgraph Workers ["Asynchronous Background Layer"]
        Celery["⚡ Celery Worker (Concurrency=2)<br/>(Async PDF Generation, Heavy Ingestion, Batch Auditing)"]
    end

    RouterAdmin & RouterUpload -.->|Enqueue Task| Celery
    Celery -.->|Execute Off-Thread| A2 & A6

    %% ── Persistent Data Storage Layer ─────────────────────────────────────
    subgraph DataLayer ["Persistent Data Storage & Caching Layer"]
        Postgres[(🐘 PostgreSQL DB<br/>Users, ChatLogs, Documents,<br/>ConflictFlags, ReviewQueue)]
        Chroma[(📦 ChromaDB Vector Store<br/>384-dim Embeddings,<br/>Multi-Category Collections)]
        Redis[(⚡ Redis Cache & Broker<br/>Celery Task Queue,<br/>Session Caching, Pub/Sub)]
    end

    Agents & Celery & Gateway <-->|SQL/ORM| Postgres
    A1 & A2 & A3 & A4 & A13 <-->|Vector/BM25| Chroma
    Gateway & Celery <-->|Broker/Cache| Redis
```

---

## Architectural Highlights for Slide Deck

1. **Role-Based Route Protection**: Security dependencies (`require_admin` vs. `require_admin_or_manager`) enforce access directly at the API gateway layer before any agent processing begins.
2. **Hybrid Retrieval Pipeline**: The `Query Agent` executes simultaneous sparse BM25 keyword matching and dense vector embedding retrieval across `ChromaDB` collections.
3. **Automated Governance & Triage**: Any query scoring below confidence thresholds or flagged with a compliance gap is automatically pushed to the `Review Queue Manager` and `Postgres` review table.
4. **Resilient Microservices**: Containerized separation of web handling (`FastAPI`), UI rendering (`Next.js`), background processing (`Celery`), and state storage (`Postgres` + `Chroma` + `Redis`).
