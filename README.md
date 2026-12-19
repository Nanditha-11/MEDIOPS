# MEDIOPS – Agentic AI-Based Hospital Operations Management System

MEDIOPS is a full-stack, role-based Hospital Operations Management Platform built with **React + Vite + Tailwind CSS**, **FastAPI + SQLAlchemy + Pydantic**, **PostgreSQL + pgvector**, **LangGraph**, **Ollama**, and **Sentence Transformers + PyPDF RAG**.

## Technology Stack

- **Frontend:** React 18, Vite, Tailwind CSS, React Router, Axios, Lucide React icons
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Pydantic v2, bcrypt, PyJWT
- **Database:** PostgreSQL 16 + `pgvector` (with configurable local SQLite dev fallback when PostgreSQL is offline)
- **Agentic AI:** LangGraph Supervisor Agent coordinating 10 specialized operational agents, Ollama local LLM (`llama3.2`), with automatic simulated mode when Ollama is offline
- **RAG:** PyPDF, LangChain text splitters, Sentence Transformers (`all-MiniLM-L6-v2`), PostgreSQL `pgvector`

## Project Structure

```
MEDIOPS-MAJORPROJECT/
├── frontend/                  # React + Vite + Tailwind CSS frontend
│   └── src/
│       ├── components/        # Reusable UI components (DataTable, Charts, Modals, ApprovalPanel, etc.)
│       ├── context/           # AuthContext, ToastContext
│       ├── layouts/           # DashboardLayout (Sidebar + Topbar)
│       ├── pages/             # Login, Dashboard, and all 15+ operational module pages
│       ├── routes/            # Role-guarded ProtectedRoute
│       └── services/          # Axios API client
├── backend/
│   ├── app/
│   │   ├── api/routes/        # REST APIs for all 15 modules + auth + audit
│   │   ├── agents/            # LangGraph Supervisor + 10 specialized agents
│   │   ├── core/              # JWT security, bcrypt, RBAC permissions
│   │   ├── database/          # PostgreSQL + pgvector connection & synthetic seed data
│   │   ├── llm/               # Ollama client + clinical safety guardrails
│   │   ├── models/            # 31 normalized SQLAlchemy tables
│   │   ├── rag/               # PyPDF + LangChain + SentenceTransformers + pgvector RAG
│   │   └── utils/             # Audit logger & notifications
│   ├── tests/                 # End-to-end pytest suite
│   └── requirements.txt
├── documents/                 # Uploaded hospital SOP PDFs
├── sample_data/               # Synthetic demonstration metadata
└── docker-compose.yml         # PostgreSQL (pgvector:pg16) & Ollama services
```

## Quick Start

### 1. Start PostgreSQL (pgvector) & Ollama (Optional via Docker)
```bash
docker compose up -d
docker exec -it mediops-ollama ollama pull llama3.2
```
*(If PostgreSQL or Ollama is not running locally, MEDIOPS detects the offline state, activates local SQLite dev fallback if `ALLOW_SQLITE_DEV_FALLBACK=true`, and clearly labels AI responses as `Simulated (Ollama offline)`.)*

### 2. Start Backend API
```bash
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 3. Start Frontend UI
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Demonstration Accounts (Synthetic Data)

Default password for all demo accounts: `Password@123`

| Role | Username | Email |
| :--- | :--- | :--- |
| Admin | `admin` | `admin@mediops.local` |
| Doctor | `dr.sharma` | `sharma@mediops.local` |
| Nurse | `nurse.patel` | `patel@mediops.local` |
| Receptionist | `reception.rao` | `rao@mediops.local` |
| Pharmacist | `pharma.iyer` | `iyer@mediops.local` |
| Lab Staff | `lab.verma` | `verma@mediops.local` |
| Hospital Manager | `manager.nair` | `nair@mediops.local` |

## Clinical Safety & AI Guardrails

- **No Autonomous Clinical Decisions:** AI agents never diagnose diseases, prescribe medicines, or decide treatments.
- **Human-in-the-Loop Gate:** The LangGraph Supervisor's Emergency Bed Placement workflow generates a proposed plan and halts at `awaiting_approval`. Database allocations only execute after explicit approval by authorized staff.
- **Role-Based Document RAG:** Hospital SOP retrieval filters documents by user role *before* vector similarity search.
