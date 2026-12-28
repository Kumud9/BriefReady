# BriefReady

**Transform unstructured client requests into evidence-backed, editable project briefs.**

Built by **QuadraNova**, BriefReady is a full-stack AI requirement clarification platform that converts messy client emails, discovery notes, and chat messages into structured project briefs grounded in verbatim source evidence. Instead of guessing missing details or silently confirming vague phrases, BriefReady enforces a strict verification rule: **No Evidence, No Confirmation.**

---

## Table of Contents

1. [Project Title and Introduction](#1-project-title-and-introduction)
2. [Problem Statement](#2-problem-statement)
3. [Our Solution](#3-our-solution)
4. [Key Features](#4-key-features)
5. [Application Workflow](#5-application-workflow)
6. [System Architecture](#6-system-architecture)
7. [Technology Stack](#7-technology-stack)
8. [Project Structure](#8-project-structure)
9. [Installation and Local Setup](#9-installation-and-local-setup)
10. [Environment Variables](#10-environment-variables)
11. [API Documentation](#11-api-documentation)
12. [Testing and Verification](#12-testing-and-verification)
13. [Deployment](#13-deployment)
14. [Security and Error Handling](#14-security-and-error-handling)
15. [Current Limitations and Future Improvements](#15-current-limitations-and-future-improvements)
16. [Team](#16-team)

---

## 1. Project Title and Introduction

**BriefReady** helps software agencies, freelance developers, product managers, and technical leads turn early-stage client messages into actionable engineering and scoping documents.

* **Target Users:** Software agencies, independent consultants, product managers, and engineering leads handling inbound discovery requests.
* **Primary Use Case:** Pasting a raw client message (for example, *"Build a modern website quickly."* or a multi-paragraph feature request), extracting verifiable requirements, surfacing ambiguities and omissions, collecting clarification answers, and exporting a clean Markdown brief before quoting or writing code.

---

## 2. Problem Statement

Early project discovery rarely arrives as a clean specification. Client requests typically combine concrete deliverables with vague descriptors (*"modern"*, *"fast"*, *"simple"*), hidden contradictions (*"offline-only"* alongside *"real-time cloud sync"*), and omitted planning blockers (deadlines, budgets, hosting ownership, payment providers, or user roles).

Without a structured verification pass:

* Teams treat assumptions as confirmed scope, leading to mid-sprint rework and scope creep.
* Generic AI summarizers often hallucinate features, invent budgets or timelines, or mark subjective requests as confirmed facts.
* Important follow-up questions are missed before kickoff, delaying delivery and eroding client trust.

---

## 3. Our Solution

BriefReady combines structured LLM extraction (Google Gemini via `google-genai`) with a deterministic Python verification layer and a responsive React workspace:

1. **Structured Extraction:** Decomposes raw client prose into atomic requirements, unresolved sub-details, explicit exclusions, and missing planning fields using strict Pydantic v2 schemas.
2. **Deterministic Evidence Grounding:** Checks every extracted requirement and exclusion against the sanitized original request. Any confirmed item without a verbatim substring match is automatically downgraded or rejected.
3. **Interactive Clarification Loop:** Generates prioritized clarification questions (`P1` blocking, `P2` scope, `P3` operational), validates client answers deterministically (`answered`, `needs_follow_up`, or `unresolved`), and regenerates an updated `ProjectBrief` while keeping original evidence separate from clarification replies.
4. **Editable Workspace & Export:** Lets reviewers inspect highlighted source quotes side by side with extracted fields, edit/add/delete items and checklist entries, and copy or download the complete brief as Markdown.

---

## 4. Key Features

### Implemented Features

* **Atomic Requirement Extraction (`POST /api/analyze` & `POST /api/generate-brief`):** Extracts requirements across `9` categories (`feature`, `deliverable`, `deadline`, `constraint`, `design`, `integration`, `technology`, `responsibility`, `other`).
* **Ambiguity & Missing-Information Detection:** Separates `confirmed` facts from `unclear` statements and omitted `missing` planning blockers across `16` missing-information categories, and reconciles opposing exclusions/timelines/conflict pairs.
* **Evidence Linking ("No Evidence, No Confirmation"):** Enforced on both the backend (`backend/ai/evidence.py`, `backend/app/services/evidence.py`) and frontend (`frontend/src/utils/highlightEvidence.js`). Clicking or hovering an item highlights its exact quote inside the sticky `Original Client Message` panel.
* **Prioritized Clarification Questions & Multi-Turn Resolution:** Ranks questions by priority (`P1`/`P2`/`P3`), supports one-click copy, and—when a guest brief session is started via `Generate Final Brief`—accepts inline answers (`POST /api/clarifications/answer`) and regenerates the brief (`POST /api/generate-brief/updated`).
* **Deliverables Checklist:** Generates deliverable checklist entries from confirmed requirements (`deliverable`, `feature`, `integration`, `design`, `technology`) and allows toggling, editing, deleting, and adding custom deliverables or acceptance criteria.
* **Editable Brief & Markdown Export:** Supports inline editing of the project title, extracted items, and checklist items, with one-click clipboard copy and `.md` file download (`briefready-summary.md`).
* **Optional Offline Sample Mode:** Preserves `mockBrief.js` fallback via `VITE_USE_MOCK_API=true` for UI previews without a live backend.

### Backend-Implemented / UI-Pending Features

* **User Accounts & Saved Session History (`/api/auth/*`, `/api/sessions*`):** Registration, Argon2id + JWT login, and authenticated session listing/retrieval are implemented and tested on the FastAPI backend (`backend/app/auth/` and `backend/app/routes.py`). The React frontend currently uses the public guest workflow and does not yet include login, registration, or saved-session history screens.

---

## 5. Application Workflow

1. **Submit Request:** The user enters a client message in `RequestComposer` (up to `5,000` characters) or clicks **Try Example** / **Preview sample brief**.
2. **Analyze & Ground:** The frontend sends `POST /api/analyze` (`{ "message": "..." }`) with a `70`s client timeout (`60`s backend AI timeout). FastAPI runs Gemini extraction, verifies verbatim quotes, and returns `{ items, questions, checklist }`.
3. **Review Evidence & Edit:** `BriefWorkspace` renders the `Original Client Message` on the left and tabs (`Extracted Items`, `Clarification Questions`, `Deliverables Checklist`) on the right. Reviewers inspect highlights, edit or add fields, and filter by status.
4. **Generate Final Brief & Answer Clarifications:** In `Clarification Questions`, clicking **Generate Final Brief** calls `POST /api/generate-brief`, creating a persisted guest session (`gs_*` + `X-Guest-Token`). Submitting inline answers calls `POST /api/clarifications/answer`, and clicking **Update Brief** calls `POST /api/generate-brief/updated`.
5. **Export:** Clicking **Copy Brief** or **Export Brief** formats the current title, original message, structured items, questions, and checklist into Markdown.

```mermaid
flowchart LR
    U["User enters client request in React UI"] --> API["briefApi.js sends POST /api/analyze"]
    API --> Proxy["Vite dev proxy (/api to 127.0.0.1:8000)"]
    Proxy --> Route["FastAPI app/routes.py"]
    Route --> Extract["ai/extraction.py calls Gemini API"]
    Extract --> Verify["ai/evidence.py & services/evidence.py verify quotes"]
    Verify --> Resp["Structured items, P1-P3 questions & checklist"]
    Resp --> UI["BriefWorkspace renders highlights & editable tabs"]
    UI --> Gen["Optional: POST /api/generate-brief creates gs_* guest session"]
    Gen --> Ans["POST /api/clarifications/answer validates replies"]
    Ans --> Upd["POST /api/generate-brief/updated refreshes brief"]
    Upd --> Export["Copy or download briefready-summary.md"]
```

---

## 6. System Architecture

BriefReady separates presentation (`frontend/`), HTTP API/auth/rate-limiting (`backend/app/`), and domain AI/verification logic (`backend/ai/`):

```mermaid
flowchart LR
    subgraph Frontend ["Frontend (React 19 + Vite 6 + Tailwind CSS 4)"]
        App["App.jsx & BriefWorkspace.jsx"]
        ApiClient["services/briefApi.js"]
        Guard["utils/highlightEvidence.js"]
        Export["utils/exportBrief.js"]
        App --> ApiClient
        App --> Guard
        App --> Export
    end

    subgraph BackendAPI ["Backend HTTP Layer (backend/app/)"]
        Main["app/main.py (CORS, Lifespan, Error Handlers)"]
        Routes["app/routes.py & app/auth/router.py"]
        Rate["app/rate_limit.py (Sliding Window)"]
        Auth["app/auth/security.py (Argon2id + JWT)"]
        Adapter["app/services/ai.py & app/services/evidence.py"]
        Main --> Routes
        Routes --> Rate
        Routes --> Auth
        Routes --> Adapter
    end

    subgraph AICore ["AI & Persistence Core (backend/ai/)"]
        Extraction["ai/extraction.py (client_request tag fencing)"]
        Evidence["ai/evidence.py (Quote & Conflict Engine)"]
        Brief["ai/brief.py (ProjectBrief Builder)"]
        Clarify["ai/clarifications.py (Answer Validator & Store)"]
        Schemas["ai/schemas.py (Pydantic v2 Validators)"]
        Extraction --> Evidence --> Brief
        Brief --> Clarify
        Extraction --> Schemas
    end

    Gemini["Google Gemini API (google-genai)"]
    SQLite["SQLite (data/briefready_sessions.db)"]

    ApiClient -->|"JSON over HTTP (/api/*)"| Main
    Adapter --> Extraction
    Adapter --> Clarify
    Extraction -->|"Structured JSON Schema"| Gemini
    Auth --> SQLite
    Clarify --> SQLite
```

### Key Modules and Responsibilities

* **Frontend (`frontend/src/`):**
  * `services/briefApi.js`: Manages `fetch` calls with `AbortController` (`70,000` ms timeout), maps `AnalyzeResponse` and `UnifiedProjectBrief` payloads to UI data structures, sends `X-Guest-Token`, and maps `4xx`/`5xx` responses to `BriefApiError`.
  * `utils/highlightEvidence.js`: Re-verifies verbatim quotes client-side (`normalizeBriefItems`) and computes non-overlapping highlight spans (`buildHighlightSegments`).
  * `components/`: Editorial workspace split (`ClientMessageCard.jsx`, `BriefWorkspace.jsx`, `ExtractedItemsTab.jsx`, `ClarificationQuestionsTab.jsx`, `DeliverablesChecklistTab.jsx`, `RequestComposer.jsx`, `InlineErrorBanner.jsx`, `Header.jsx`).
* **Backend HTTP & Auth (`backend/app/`):**
  * `app/main.py`: FastAPI `1.1.0` entrypoint configuring CORS (`FRONTEND_ORIGIN`), lifespan startup DB hydration/expired-guest cleanup, and standardized JSON error envelopes (`AppError`, `RequestValidationError`, `StarletteHTTPException`).
  * `app/routes.py` & `app/auth/router.py`: Exposes the `11` REST endpoints, sliding-window rate limits, and optional/required JWT dependencies.
  * `app/services/ai.py` & `app/services/evidence.py`: Adapts the `ai/` pipeline for `/api/analyze` and enforces guest/user session ownership and TTL expiration.
* **AI & Persistence Core (`backend/ai/`):**
  * `ai/extraction.py` & `ai/prompts.py`: Wraps untrusted input inside `<client_request>` tags and calls `google-genai` (`response_mime_type="application/json"`, `response_schema=ProjectAnalysis`, `temperature=0.1`).
  * `ai/evidence.py`: Strips injection override clauses, rejects fabricated quotes, reconciles contradictions, and filters redundant missing fields.
  * `ai/brief.py` & `ai/clarifications.py`: Builds `ProjectBrief` objects, validates clarification replies deterministically, and persists `clarification_sessions` and `clarification_answers` in SQLite.

---

## 7. Technology Stack

| Layer | Technology | Version / Spec | Why It Is Used |
|---|---|---|---|
| **Frontend UI** | React + React DOM | `^19.1.0` | Component-driven workspace state and interactive inline editing without heavy state libraries. |
| **Build Tool & Dev Proxy** | Vite + `@vitejs/plugin-react` | `^6.3.5` / `^4.5.0` | Fast HMR, ESM bundling, and `/api` proxy forwarding to `127.0.0.1:8000` during local development. |
| **Styling & Icons** | Tailwind CSS + `@tailwindcss/vite` + `lucide-react` | `^4.1.7` / `^0.511.0` | Utility-first styling with custom editorial theme tokens in `src/index.css` and lightweight SVG icons. |
| **Backend Framework** | FastAPI + Uvicorn | `>=0.115.0` / `>=0.30.0` | Typed Python API routes, async timeout control, dependency injection, and built-in OpenAPI/Swagger docs. |
| **Validation & Settings** | Pydantic + `pydantic-settings` + `python-dotenv` | `>=2.0.0` / `>=1.0.0` | Strict request/response validation, cross-field brief integrity checks, and `.env` configuration. |
| **AI Integration** | `google-genai` | Declared in `requirements.txt` | Structured JSON extraction constrained directly to the `ProjectAnalysis` Pydantic schema (`temperature=0.1`). |
| **Auth & Security** | `PyJWT` + `argon2-cffi` + `email-validator` | `>=2.8.0` / `>=23.1.0` / `>=2.0.0` | Argon2id password hashing and HS256/384/512 JWT signing for user accounts and saved sessions. |
| **Database** | SQLite (`sqlite3` stdlib) | Built-in | Zero-configuration local persistence for `users`, `clarification_sessions`, and `clarification_answers`. |
| **Testing** | `pytest` | `>=8.0.0` | Automated unit, regression, auth, and integration testing with isolated temporary SQLite databases. |

---

## 8. Project Structure

Generated artifacts (`node_modules/`, `dist/`, `venv/`, `__pycache__/`, `.pytest_cache/`) and local secrets/databases (`.env`, `.env.local`, `data/*.db`) are excluded by `.gitignore`.

```text
Briefready/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example
│   ├── .gitignore
│   ├── pytest.ini
│   ├── README.md
│   ├── requirements.txt
│   ├── ai/
│   │   ├── brief.py                 # ProjectBrief & deliverables checklist builder
│   │   ├── clarifications.py        # Answer validation, guest/user isolation & SQLite store
│   │   ├── config.py                # Environment settings loader
│   │   ├── evidence.py              # Injection stripping, quote verification & conflict reconciliation
│   │   ├── extraction.py            # Gemini structured extraction client
│   │   ├── main.py                  # Legacy standalone AI FastAPI module (kept for AI unit tests)
│   │   ├── prompts.py               # Extraction system prompt
│   │   └── schemas.py               # Pydantic v2 models & integrity validators
│   ├── app/
│   │   ├── config.py                # CORS, JWT, guest TTL & rate-limit settings
│   │   ├── errors.py                # AppError exception type
│   │   ├── main.py                  # Primary FastAPI entrypoint
│   │   ├── models.py                # Endpoint request/response schemas
│   │   ├── rate_limit.py            # In-memory sliding-window rate limiter
│   │   ├── routes.py                # /health & /api/* endpoints
│   │   ├── auth/                    # Argon2id + JWT router, dependencies, schemas & UserStore
│   │   ├── services/                # AI pipeline adapter & AnalyzeResponse evidence guard
│   │   └── (api, core, prompts, schemas stubs)  # 14 preserved 0-byte Milestone-0 placeholders
│   ├── evaluation/
│   │   ├── datasets/benchmark_requests.json     # 40-case benchmark dataset
│   │   ├── evaluator.py
│   │   ├── metrics.py
│   │   ├── run_evaluation.py
│   │   └── schemas/benchmark_schema.py
│   └── tests/                       # 161 pytest tests across 17 test modules
└── frontend/
    ├── .env.example
    ├── README.md
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── vite.config.js               # Port 5173 + /api -> http://127.0.0.1:8000 proxy
    └── src/
        ├── App.jsx
        ├── index.css
        ├── main.jsx
        ├── components/
        │   ├── BriefWorkspace.jsx
        │   ├── ClarificationQuestionsTab.jsx
        │   ├── ClientMessageCard.jsx
        │   ├── CopyMorphIcon.jsx
        │   ├── DeliverablesChecklistTab.jsx
        │   ├── EditorialVisuals.jsx
        │   ├── ExtractedItemsTab.jsx
        │   ├── Header.jsx
        │   ├── InlineErrorBanner.jsx
        │   └── RequestComposer.jsx
        ├── data/
        │   └── mockBrief.js
        ├── services/
        │   └── briefApi.js
        └── utils/
            ├── exportBrief.js
            └── highlightEvidence.js
```

---

## 9. Installation and Local Setup

### Prerequisites

* **Python** `3.11+` (verified locally with `Python 3.13.2`)
* **Node.js** & **npm** (for React/Vite; verified with `Node.js v24.14.0`)
* **Google Gemini API key** (required for live AI calls; optional only if running frontend mock mode)

### 1. Clone the Repository

```bash
git clone https://github.com/Kumud9/BriefReady.git
cd BriefReady
```

### 2. Backend Setup (`backend/`)

**Windows PowerShell:**

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

**macOS / Linux Bash:**

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` and set `GEMINI_API_KEY` and `GEMINI_MODEL` (for example, `gemini-3.1-flash-lite`). Set `JWT_SECRET_KEY` (`>= 32` bytes) as well if you plan to call authenticated `/api/auth/*` or `/api/sessions*` routes.

### 3. Frontend Setup (`frontend/`)

From the repository root in a second terminal:

**Windows PowerShell:**

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.local
```

**macOS / Linux Bash:**

```bash
cd frontend
npm ci
cp .env.example .env.local
```

By default, `frontend/.env.example` sets `VITE_USE_MOCK_API=false` so requests go to the live backend via Vite's `/api` proxy.

### 4. Run Both Services Simultaneously

Keep **two terminals** open:

* **Terminal 1 (Backend on port `8000`):**

  ```powershell
  # From BriefReady/backend (with venv active)
  uvicorn app.main:app --reload --port 8000
  ```

* **Terminal 2 (Frontend on port `5173`):**

  ```powershell
  # From BriefReady/frontend
  npm run dev -- --port 5173
  ```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`. Verify the footer reads `Mode: live API (/api/analyze)`.

---

## 10. Environment Variables

Never commit `backend/.env`, `frontend/.env.local`, or real API keys/secrets. Both files are excluded by `.gitignore`.

### Backend (`backend/.env.example`)

| Variable | Required | Default / Placeholder | Purpose |
|---|---|---|---|
| `APP_NAME` | No | `BriefReady` | Application label in template metadata. |
| `FRONTEND_ORIGIN` | No | `http://localhost:5173` | Comma-separated allowed CORS origins (`*` is rejected when `allow_credentials=True`). |
| `GEMINI_API_KEY` | **Yes** (live AI) | `your_gemini_api_key_here` | Google Gemini API key read by `ai/config.py`. |
| `GEMINI_MODEL` | **Yes** (live AI) | `gemini-3.1-flash-lite` | Gemini model identifier passed to `google-genai`. |
| `GEMINI_REQUEST_TIMEOUT_SECONDS` | No | `60.0` | HTTP timeout (seconds) for each Gemini API request. |
| `AI_TIMEOUT_SECONDS` | No | `60` | FastAPI route `asyncio.wait_for` timeout (`504 AI_TIMEOUT`). |
| `BRIEFREADY_DB_PATH` | No | `data/briefready_sessions.db` | SQLite database file path for users, sessions, and clarification answers. |
| `GUEST_SESSION_TTL_HOURS` | No | `24.0` | Lifetime (hours) for unauthenticated guest sessions. |
| `RATE_LIMIT_ENABLED` | No | `true` | Enables/disables in-memory sliding-window rate limiting. |
| `RATE_LIMIT_AI_PER_MINUTE` | No | `20` | Requests/minute limit per IP/user on `/api/analyze` and `/api/generate-brief`. |
| `RATE_LIMIT_CLARIFICATION_PER_MINUTE` | No | `60` | Requests/minute limit per IP/user on `/api/clarifications/answer` and `/api/generate-brief/updated`. |
| `JWT_SECRET_KEY` | **Yes** (for `/api/auth/*` & `/api/sessions*`) | `replace_with_a_strong_random_secret_at_least_32_bytes` | HMAC signing secret (`>= 32` UTF-8 bytes); omits cause `500 AUTH_CONFIG_ERROR` on auth/JWT routes. |
| `JWT_ALGORITHM` | No | `HS256` | Allowed values: `HS256`, `HS384`, `HS512`. |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | No | `60` | JWT expiration window in minutes. |
| `EVALUATION_REQUEST_INTERVAL_SECONDS` | No | `4.5` | Delay between sequential requests in live evaluation runs. |
| `EVALUATION_MAX_RETRIES` | No | `3` | Retry limit for `429`/timeout in `evaluation/evaluator.py`. |
| `EVALUATION_BASE_BACKOFF_SECONDS` | No | `5.0` | Exponential backoff base delay (evaluation only). |
| `EVALUATION_MAX_BACKOFF_SECONDS` | No | `60.0` | Exponential backoff cap (evaluation only). |

### Frontend (`frontend/.env.example`)

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `VITE_USE_MOCK_API` | No | `false` | Set to `true` to use offline sample data (`src/data/mockBrief.js`) instead of the FastAPI backend. |
| `VITE_API_BASE_URL` | No | *(empty — uses `/api`)* | Set to your deployed backend origin (e.g., `https://your-backend.onrender.com`) when not using Vite's `/api` dev proxy. |

---

## 11. API Documentation

When the backend is running locally on port `8000`, interactive API documentation is available at:

* **Swagger UI:** `http://127.0.0.1:8000/docs`
* **ReDoc:** `http://127.0.0.1:8000/redoc`
* **OpenAPI Schema:** `http://127.0.0.1:8000/openapi.json`

All error responses use a unified envelope:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "String should have at least 1 character"
  }
}
```

### Implemented Endpoints

| Method | Route | Auth | Purpose | Common Error Codes |
|---|---|---|---|---|
| `GET` | `/health` | Public | Liveness check (`{"status":"ok"}`) | — |
| `POST` | `/api/analyze` | Optional Bearer JWT | Extracts grounded items, questions, and checklist | `400`, `401`, `422`, `429`, `502`, `504` |
| `POST` | `/api/generate-brief` | Optional Bearer JWT | Generates `UnifiedProjectBrief` and creates user or `gs_*` guest session | `400`, `401`, `422`, `429`, `502`, `504` |
| `POST` | `/api/clarifications/answer` | Bearer JWT or `X-Guest-Token` | Validates and records a clarification answer | `400`, `401`, `403`, `404`, `410`, `422`, `429` |
| `POST` | `/api/generate-brief/updated` | Bearer JWT or `X-Guest-Token` | Regenerates `UnifiedProjectBrief` with resolved answers | `400`, `401`, `403`, `404`, `410`, `422`, `429` |
| `POST` | `/api/auth/register` | Public | Registers a user account (`201`) | `409`, `422` |
| `POST` | `/api/auth/login` | Public | Authenticates credentials and returns Bearer JWT | `401`, `422`, `500` |
| `GET` | `/api/auth/me` | Bearer JWT required | Returns authenticated `UserPublic` | `401`, `500` |
| `POST` | `/api/auth/logout` | Bearer JWT required | Stateless client-discard logout confirmation | `401`, `500` |
| `GET` | `/api/sessions` | Bearer JWT required | Lists authenticated user's persisted sessions | `401`, `500` |
| `GET` | `/api/sessions/{session_id}` | Bearer JWT required | Retrieves full `SessionDetailResponse` for owned session | `401`, `403`, `404`, `500` |

### Example: `POST /api/analyze`

**Request:**

```json
{
  "message": "Build a modern website quickly."
}
```

**Response (`200 OK`):**

```json
{
  "items": [
    {
      "field": "website",
      "value": "Website",
      "status": "confirmed",
      "evidence": "website"
    },
    {
      "field": "modern_visual_style",
      "value": "The website should have a modern aesthetic.",
      "status": "unclear",
      "evidence": "modern"
    },
    {
      "field": "delivery_deadline",
      "value": null,
      "status": "missing",
      "evidence": null
    }
  ],
  "questions": [
    {
      "priority": 1,
      "text": "You mentioned wanting this done 'quickly'. Do you have a specific target launch date in mind?"
    }
  ],
  "checklist": [
    "A new website build."
  ]
}
```

### Example: Guest Clarification Session Flow

1. **`POST /api/generate-brief`**
   * **Request:** `{"project_request": "Build a modern website for a dental clinic with online appointment booking by next month."}`
   * **Response (`200 OK`):** Returns `UnifiedProjectBrief` with `session_id` (e.g. `"gs_..."`), `session_type: "guest"`, `guest_token` (also sent in `X-Guest-Token` header), `expires_at`, `project_overview`, `confirmed_requirements`, `unclear_requirements`, `missing_information`, `clarification_questions`, `deliverables_checklist`, and `scope_boundaries`.
2. **`POST /api/clarifications/answer`**
   * **Header:** `X-Guest-Token: <guest_token>`
   * **Request:** `{"session_id": "gs_...", "question_id": "q-1", "answer": "Use Calendly and launch on January 25, 2027."}`
   * **Response (`200 OK`):** `{"session_id": "gs_...", "question_id": "q-1", "status": "answered", "resolved": true, "follow_up_question": null, "reason": "..."}`
3. **`POST /api/generate-brief/updated`**
   * **Header:** `X-Guest-Token: <guest_token>`
   * **Request:** `{"session_id": "gs_..."}`
   * **Response (`200 OK`):** Returns the updated `UnifiedProjectBrief` with `resolved_clarifications` updated and `guest_token: null`.

---

## 12. Testing and Verification

### Backend Automated Tests (`pytest`)

`backend/tests/conftest.py` mocks Gemini responses and uses temporary per-test SQLite databases (`tmp_path`), so running `pytest` makes no live Gemini calls and does not modify `backend/data/briefready_sessions.db`.

```powershell
# From BriefReady/backend (with venv active)
pytest -v
```

* **Verified Result (after final backend edit):** **`161 passed in 47.66s`** (`0` failed, `0` skipped).

### Frontend Production Build

```powershell
# From BriefReady/frontend
npm run build
```

* **Verified Result (after final frontend edit):** **`vite v6.4.6` production build succeeded** (`1643` modules transformed, built in `4.25s`–`5.23s`; output in `frontend/dist/`).

### End-to-End & Browser QA Summary

* **Live Browser QA (Headless Chrome via `playwright-core` against FastAPI on `8000` + Vite on `5173`):**
  * Verified `POST /api/analyze` (`200 OK`) for both short (`"Build a modern website quickly."`: `5` items, `2` highlights, `4` questions, `1` checklist item) and detailed requests (`8` items, `8` highlights, `6` checklist items).
  * Verified inline editing/deleting of requirements, title editing, `POST /api/generate-brief` (`200`), `POST /api/clarifications/answer` (`200`, `resolved: true`), `POST /api/generate-brief/updated` (`200`), Markdown clipboard copy + `briefready-summary.md` download, mobile (`390×844`) and desktop (`1280×800`) layout with zero horizontal overflow, backend-down error banner (`HTTP 500`), guest session persistence across backend restart, `403` on mismatched `X-Guest-Token`, `401` on unauthenticated `/api/sessions`, and `0` browser console/page errors.
* **AI Benchmark Suite (`backend/evaluation/`):**
  * Mock wiring dry-run: `python -m evaluation.run_evaluation --mode mock` (`40/40` in `evaluation/reports/latest_mock_report.md`).
  * Live 40-case Gemini benchmark (`evaluation/reports/latest_live_report.md`, model `gemini-3.1-flash-lite`) recorded `40/40` completed (`0.9927` extraction F1, `1.0000` evidence grounding, `2.57s` average latency) prior to the later `ai/brief.py` partial-clarification refinement and `app/routes.py` error-logging update.

---

## 13. Deployment

No live cloud URL is currently deployed. To deploy BriefReady in production, deploy the frontend and backend as separate services with the following configuration:

### Frontend (Vercel or Static Hosting)

* **Root Directory:** `frontend`
* **Build Command:** `npm ci && npm run build` (or `npm run build`)
* **Output Directory:** `dist`
* **Environment Variables:**
  * `VITE_USE_MOCK_API=false`
  * `VITE_API_BASE_URL=https://<your-backend-domain>` — **Required in production**, because Vite's `server.proxy` (`/api` → `http://127.0.0.1:8000`) only runs during `vite` dev server sessions and does not exist in static `dist/` builds.

### Backend (Render or ASGI Container Host)

* **Root Directory:** `backend`
* **Build Command:** `pip install -r requirements.txt`
* **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
  * **Important:** Run with **a single worker (`--workers 1`)**, because `ClarificationSessionStore` holds an in-memory session cache alongside SQLite and `SlidingWindowRateLimiter` stores buckets in process memory. Attach a persistent disk if deploying on Render and point `BRIEFREADY_DB_PATH` to that mount so SQLite data survives redeploys.
* **Required Production Environment Variables:**
  * `GEMINI_API_KEY`
  * `GEMINI_MODEL=gemini-3.1-flash-lite`
  * `FRONTEND_ORIGIN=https://<your-frontend-domain>` (must match the exact deployed frontend origin; `*` is rejected with credentialed CORS)
  * `JWT_SECRET_KEY` (`>= 32` random bytes, required if exposing `/api/auth/*` or `/api/sessions*`)

---

## 14. Security and Error Handling

* **Prompt Injection Defenses:** `ai/extraction.py` escapes literal `<client_request>` tags and fences raw client text as untrusted data; `ai/evidence.py` strips embedded instruction-override clauses (`_strip_injection_clauses`) prior to verbatim quote verification.
* **Evidence Integrity:** Confirmed requirements without verbatim substring matches are rejected on the backend (`ai/evidence.py`, `app/services/evidence.py`) and downgraded to `unclear` on the frontend (`highlightEvidence.js`).
* **Authentication & Guest Isolation:**
  * Passwords are hashed with Argon2id (`argon2-cffi`), with dummy hash verification on unknown emails to equalize login timing.
  * JWT access tokens (`HS256`/`HS384`/`HS512`) require `JWT_SECRET_KEY >= 32` bytes; invalid Bearer headers on optional-auth routes fail closed with `401`.
  * Guest sessions store only a SHA-256 hash (`guest_token_hash`) verified via `secrets.compare_digest`, expire after `GUEST_SESSION_TTL_HOURS` (`410 SESSION_EXPIRED`), and isolate ownership (`403 SESSION_FORBIDDEN`).
  * Logout (`POST /api/auth/logout`) is stateless (`client_discard`; no server-side JWT revocation list).
* **Rate Limiting & CORS:** Sliding-window per-IP / per-user rate limiter (`429 RATE_LIMIT_EXCEEDED` with `Retry-After`) and explicit CORS origins (`FRONTEND_ORIGIN`).
* **Error Handling & Timeouts:** Unified `{"error": {"code", "message"}}` JSON envelopes on FastAPI (`400`, `401`, `403`, `404`, `409`, `410`, `422`, `429`, `500`, `502`, `504`). The frontend enforces a `70`s `AbortController` timeout (`REQUEST_TIMEOUT_MS = 70000`) above the backend's `60`s AI timeout, performs zero automatic retries on failure, and surfaces `InlineErrorBanner` with manual retry.

---

## 15. Current Limitations and Future Improvements

### Known Limitations

1. **Single-Process Persistence & Rate Limiting:** SQLite + in-memory session dict (`ClarificationSessionStore`) and in-memory `SlidingWindowRateLimiter` require `--workers 1` and cannot scale horizontally across multiple backend instances as-is.
2. **Auth & Session History UI Not Yet Wired:** `/api/auth/*` and `/api/sessions*` are implemented on the backend, while the React UI currently operates in public guest mode.
3. **`JWT_SECRET_KEY` Required for Auth Routes:** If `JWT_SECRET_KEY` is omitted from `backend/.env`, guest routes work normally, while `/api/auth/login`, `/api/sessions*`, or requests carrying an `Authorization: Bearer` header return `500 AUTH_CONFIG_ERROR`.
4. **Checklist Scope Filtering:** `deliverables_checklist` includes confirmed items in `deliverable`, `feature`, `integration`, `design`, and `technology` categories (non-deliverable constraints/deadlines stay in extracted items and timeline).
5. **Live Benchmark Metrics:** In the 40-case live evaluation (`latest_live_report.md`), missing-information precision (`0.6180`) and expected clarification topic coverage (`0.5966`) show room for refinement, and the full 40-case live benchmark has not yet been re-run after the latest `ai/brief.py` and `app/routes.py` updates.
6. **Legacy Placeholder Stubs:** Fourteen `0`-byte Milestone-0 placeholder files remain in `backend/app/` (`api/`, `core/`, `prompts/`, `schemas/`, `services/*_service.py`) alongside legacy `backend/ai/main.py`.

### Planned Improvements

* Add login, registration, and saved session history views to the React frontend.
* Move persistence and rate limiting from SQLite / process memory to PostgreSQL and Redis for multi-worker deployments.
* Add server-side token revocation / refresh tokens if immediate logout invalidation is needed.
* Improve missing-information precision and clarification topic coverage, and re-run the full 40-case live benchmark on the current codebase.

---

## 16. Team

* **QuadraNova**
