# Live Demo Incident Simulation — Expert Knowledge Copilot

This scripted walkthrough is designed for live demonstrations and evaluations of the **Expert Knowledge Copilot & Maintenance Intelligence Platform**. It showcases multi-agent collaboration, root cause analysis, automated checklist generation, regulatory compliance auditing, contradiction detection, knowledge graph relationship mapping, and role-based access control (RBAC).

---

## Demo Setup & Prerequisites

### Clean 3-Terminal Startup Sequence
1. **Terminal 1 — Free Port 3000**:
   ```powershell
   netstat -ano | findstr :3000
   taskkill /PID <that_number> /F
   ```
   *(Skip if port 3000 is already free).*
2. **Terminal 2 — Backend**:
   ```powershell
   cd "C:\Users\user\Downloads\industrial knowledge projet\backend"
   uvicorn app.main:app --reload --port 8001
   ```
   *Wait for `Application startup complete` before moving on.*
3. **Terminal 3 — Frontend**:
   ```powershell
   cd "C:\Users\user\Downloads\industrial knowledge projet\frontend"
   npm run dev
   ```
   *Confirm it says `Local: http://localhost:3000` (not 3001).*
4. Open the web interface at **[http://localhost:3000](http://localhost:3000)**.
5. Log in with the pre-seeded admin account:
   - **Email**: `admin@example.com`
   - **Password**: `admin123`

---

## Act I: Technical Lookup & Incident Investigation

### Query 1: Technical Spec Lookup with Citations (Query Agent + Vector Search)
*Context: A technician on the shop floor reports unusual pressure spikes near turbine feed pumps and needs immediate confirmation of operational limits.*

- **Input Prompt**:
  > "What are the maximum allowable operating pressure limits and grease maintenance intervals for the turbine feed pumps and valve stems?"

- **What the Audience Should Notice in the UI**:
  - **Agent Trace Badge**: Notice the active trace tag displaying `[query_agent]` as the vector search retrieves exact text chunks.
  - **Inline Citations**: Highlight the source citations (`[valve_maintenance.docx]`, `[pump_specs.pdf]`) rendered clickable or highlighted at the bottom of the response.
  - **Confidence Score**: Point out the high confidence indicator (`92-96%`) calculated by the retrieval evaluator.

---

### Query 2: Structured Root Cause Analysis & Action Items (RCA Agent + Checklist Generator)
*Context: The pressure spike caused an unexpected thermal trip on Pump #3. You need a structured root cause investigation immediately.*

- **Input Prompt**:
  > "Pump #3 experienced a sudden thermal trip following a 15% pressure surge. Perform a comprehensive Root Cause Analysis and generate an actionable inspection checklist for the field technicians."

- **What the Audience Should Notice in the UI**:
  - **Agent Trace Delegation**: The Supervisor delegates execution to `[rca_agent]` followed by `[checklist_generator]`.
  - **4-Section Structured Header**: Notice the clean, standardized markdown headers returned by the RCA Agent:
    1. `### Executive Summary`
    2. `### Potential Root Causes`
    3. `### Evidence & Diagnostics`
    4. `### Corrective Action Plan`
  - **Interactive Checklist Output**: Point out the automatically generated inspection items (`[ ] Check impeller clearance`, `[ ] Verify bearing lubrication pressure`, `[ ] Inspect mechanical seal integrity`), ready to be exported or verified in the field.

---

## Act II: Compliance Auditing & Contradiction Detection

### Query 3: Regulatory Compliance Check & Gap Flagging (Compliance Agent)
*Context: Before reopening the valve header after the trip, the team must ensure compliance with ISO-14001 and internal safety protocols.*

- **Input Prompt**:
  > "Verify if our current procedure for restarting high-pressure turbine feed pumps satisfies ISO-14001 and OSHA lockout/tagout safety regulations. Identify any missing mandatory steps."

- **What the Audience Should Notice in the UI**:
  - **Agent Trace Tag**: `[compliance_agent]` activates, comparing field actions against ingested compliance standards.
  - **Compliance Gap Alert**: Notice how the agent explicitly highlights missing safety steps (e.g., *“Gap Detected: Mandatory dual-signoff on Lockout/Tagout isolation sheet before pressurization is omitted in the quick-start guide”*).
  - **Automatic Review Flag**: Point out that because a compliance discrepancy was found, the system automatically logs a `ConflictFlag` with `flag_type="compliance_gap"`, instantly visible on the Admin Dashboard.

---

### Query 4: Knowledge Base Contradiction Detection (Conflict Detector Agent)
*Context: Engineering recently uploaded two conflicting vendor memos regarding pump bearing grease types.*

- **Input Prompt**:
  > "Check if there are any conflicting instructions or contradictions in our knowledge base regarding bearing grease specifications or lubrication intervals for pump assemblies."

- **What the Audience Should Notice in the UI**:
  - **Agent Trace Tag**: `[conflict_detector]` sweeps BM25 and vector stores across multiple document categories.
  - **Contradiction Breakdown**: Observe the side-by-side comparison returned:
    - *Document A (`memo_v1.txt`)* specifies: `Use Lithium-based grease every 30 days.`
    - *Document B (`memo_v2_updated.txt`)* specifies: `Synthetic Polyurea grease only; Lithium grease causes seal degradation.`
  - **Resolution Recommendation**: Notice that the agent advises quarantining the older document and alerts the safety officer.

---

## Act III: Deep Knowledge Graph & Architectural Visibility

### Query 5: Equipment Relationship & Failure Propagation Mapping (Knowledge Graph Agent)
*Context: You want to understand how a failure in the lube oil cooler might cascade across connected turbine subsystems.*

- **Input Prompt**:
  > "Map out the equipment relationships and failure propagation pathways between the Main Turbine Lube Oil Cooler, Feed Pumps, and Thermal Trip Sensors."

- **What the Audience Should Notice in the UI**:
  - **Agent Trace Tag**: `[knowledge_graph_agent]` traverses network entities (`Equipment`, `Subsystem`, `FailureMode`).
  - **Graph Topology Output**: Notice how the response explains upstream and downstream dependencies in clear relational bullet points, showing how thermal sensor thresholds directly interlock with pump shutoff relays.

---

## Act IV: Role-Based Access Control (RBAC) & System Health Telemetry

### Step 6: Technician Role Restriction Demo
1. **Sign Out** of `manager@example.com`.
2. **Sign In** as a field technician:
   - **Email**: `tech@example.com`
   - **Password**: `admin123`
3. Notice the top navigation bar: **Only the main Chat interface is displayed**.
4. Attempt to navigate directly to `http://localhost:3000/admin/dashboard` or `http://localhost:3000/admin/users`.
5. **What the Audience Should Notice in the UI**:
   - The user role badge displays `TECHNICIAN`.
   - The system blocks access immediately and displays a prominent **🚫 Access Restricted** card explaining that technician roles cannot access management panels.

### Step 7: Admin Full Control & Live System Health Telemetry
1. **Sign Out** of `tech@example.com`.
2. **Sign In** as the system administrator:
   - **Email**: `admin@example.com`
   - **Password**: `admin123`
3. Notice that the header badge displays `ADMIN` and all navigation links are unlocked: `Dashboard Overview`, `Document Management`, `User Management`, `Agent Monitor`.
4. Click on **Dashboard Overview** (`/admin/dashboard`):
   - **What the Audience Should Notice in the UI**:
     - **Live System Health Card**: Shows exact Postgres database size, ChromaDB total chunks & collection count, live Redis broker connectivity (`BROKER OK`), and session error counters.
     - **Flagged Conflicts Breakdown**: Displays the exact counts of `Factual Conflicts` and `Compliance Gaps` logged during Act II.
     - **Microservice Status Grid**: Confirms all 6 Docker containerized services (`backend`, `frontend`, `postgres`, `chromadb`, `redis`, `celery_worker`) are reporting `HEALTHY`.
5. Click on **User Management** (`/admin/users`):
   - Show how the administrator can dynamically change any user's role inline using the role dropdown (`admin`, `plant_manager`, `safety_officer`, `technician`, `engineer`, `viewer`).
