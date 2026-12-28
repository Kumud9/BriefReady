# BriefReady Backend — AI Requirement Clarification Engine

BriefReady is a FastAPI and Google Gemini backend service that transforms unstructured, ambiguous client project requests into structured, **evidence-backed project analyses and editable project briefs**, manages multi-turn guest and authenticated clarification sessions with SQLite persistence, and includes an automated 40-case quality evaluation framework.

---

## Table of Contents

1. [Project Overview and Problem Statement](#1-project-overview-and-problem-statement)
2. [Key Features](#2-key-features)
3. [System Architecture](#3-system-architecture)
4. [Architecture Diagram](#4-architecture-diagram)
5. [Technology Stack and Verified Versions](#5-technology-stack-and-verified-versions)
6. [Backend Directory Structure](#6-backend-directory-structure)
7. [AIML Pipeline Explanation](#7-aiml-pipeline-explanation)
8. [API Endpoint Documentation](#8-api-endpoint-documentation)
9. [Guest Access and Authentication](#9-guest-access-and-authentication)
10. [SQLite Persistence and Session Lifecycle](#10-sqlite-persistence-and-session-lifecycle)
11. [Environment Variables](#11-environment-variables)
12. [Windows PowerShell Installation Instructions](#12-windows-powershell-installation-instructions)
13. [Application Startup Instructions](#13-application-startup-instructions)
14. [Swagger and OpenAPI URLs](#14-swagger-and-openapi-urls)
15. [Testing Instructions](#15-testing-instructions)
16. [AI Evaluation Instructions](#16-ai-evaluation-instructions)
17. [Verified Evaluation Results](#17-verified-evaluation-results)
18. [Known Limitations](#18-known-limitations)
19. [Future Improvements](#19-future-improvements)

---

## 1. Project Overview and Problem Statement

Software discovery notes and early client requests frequently cause misunderstandings and scope creep because they mix concrete deliverables with vague adjectives (*"modern"*, *"fast"*, *"intuitive"*), hidden contradictions (*"offline-only"* alongside *"real-time cloud sync"*), and omitted planning blockers (missing delivery dates, unspecified payment providers, or undefined user roles).

**BriefReady** resolves these gaps before engineering starts:

- Extracts atomic, independently trackable requirements from raw client prose.
- Separates explicitly stated facts (`confirmed`) from ambiguous or conflicting statements (`unclear`) and omitted planning blockers (`missing`).
- Enforces **No Evidence, No Confirmation**: every retained requirement and explicit exclusion must carry at least one verbatim substring quote copied from the sanitized original client request.
- Generates prioritized, deduplicated clarification questions, validates client answers across multi-turn sessions, and regenerates an editable `ProjectBrief` while keeping original evidence separate from clarification answers.

---

## 2. Key Features

- **Unified FastAPI Entrypoint ([`app/main.py`](app/main.py))**: Production API serving `/health`, public guest workflow routes, optional/protected JWT auth routes, OpenAPI docs, credentialed CORS (`FRONTEND_ORIGIN`), and consistent `{"error": {"code", "message"}}` error envelopes.
- **Google Gemini Structured Extraction ([`ai/extraction.py`](ai/extraction.py))**: Uses `google-genai` structured JSON output (`response_schema=ProjectAnalysis`, `temperature=0.1`) with configurable HTTP timeout and `<client_request>` prompt-injection tagging.
- **Deterministic Evidence & Conflict Engine ([`ai/evidence.py`](ai/evidence.py))**: Strips injection override clauses, verifies verbatim contiguous substring quotes (`verify_evidence_with_report`), reconciles opposing exclusions/timelines/conflict pairs as `unclear`, and suppresses redundant or speculative missing fields.
- **Parent-Child Ambiguity Linking ([`ai/brief.py`](ai/brief.py))**: Links child `unresolved_details` to their parent requirement (for example, keeping a deliverable `confirmed` while its provider remains pending) and filters out resolved child details from `what_remains_unclear` after partial clarification.
- **Neutral Security & Domain Questioning**: Avoids inventing unrequested jurisdiction-specific compliance regulations when asking general security/privacy clarification questions.
- **Public Guest Workflow + JWT Auth ([`app/auth/`](app/auth/), [`app/services/ai.py`](app/services/ai.py))**: Supports zero-login guest brief creation (`gs_*` session ID + `X-Guest-Token`), cross-session ownership isolation, TTL expiration, per-IP/per-user rate limiting, and Argon2id + HS256 JWT authentication.
- **SQLite Session & User Persistence ([`ai/clarifications.py`](ai/clarifications.py), [`app/auth/security.py`](app/auth/security.py))**: Persists `users`, `clarification_sessions`, and `clarification_answers` with startup hydration and automatic cleanup of expired guest sessions.
- **Automated Testing & 40-Case Evaluation Harness ([`tests/`](tests/), [`evaluation/`](evaluation/))**: 161 pytest unit/regression/integration tests plus mock and live Gemini benchmark runners.

---

## 3. System Architecture

The unified backend runs out of [`app/main.py`](app/main.py) without modifying or duplicating core AIML logic in [`ai/`](ai/):

1. **API & Auth Layer (`app/`)**:
   - [`app/routes.py`](app/routes.py) handles HTTP validation, rate limiting ([`app/rate_limit.py`](app/rate_limit.py)), optional/required auth dependencies ([`app/auth/dependencies.py`](app/auth/dependencies.py)), and exception mapping ([`app/errors.py`](app/errors.py)).
   - [`app/auth/router.py`](app/auth/router.py) and [`app/auth/security.py`](app/auth/security.py) manage user registration, login (Argon2id + HS256 JWT), `/api/auth/me`, and stateless `/api/auth/logout`.
2. **AI Adapter Layer ([`app/services/ai.py`](app/services/ai.py) & [`app/services/evidence.py`](app/services/evidence.py))**:
   - Bridges `/api/analyze`, `/api/generate-brief`, `/api/clarifications/answer`, `/api/generate-brief/updated`, and `/api/sessions*` directly to `ai.extraction`, `ai.evidence`, `ai.brief`, and `ai.clarifications`.
   - Enforces actor ownership (`user_id` or hashed `guest_token`) and guest TTL expiration (`GUEST_SESSION_TTL_HOURS`).
3. **AIML Core Pipeline (`ai/`)**:
   - Strictly isolated domain modules (`ai/prompts.py`, `ai/schemas.py`, `ai/extraction.py`, `ai/evidence.py`, `ai/brief.py`, `ai/clarifications.py`) with zero circular imports verified by static AST inspection.
   - Note: Standalone [`ai/main.py`](ai/main.py) remains preserved for direct AI-only unit tests (`test_extraction.py`, `test_brief.py`, `test_clarifications.py`).

---

## 4. Architecture Diagram

```mermaid
flowchart LR
    Client["Client / Frontend / Guest"] --> FastAPI["FastAPI App (app/main.py & app/routes.py)"]
    FastAPI -->|"Auth / Guest Token + Rate Limit"| Adapter["AI Service Adapter (app/services/ai.py)"]
    Adapter -->|"analysis / generate_brief"| Extraction["AIML Pipeline (ai/extraction.py & ai/prompts.py)"]
    Extraction -->|"Structured JSON Request"| Gemini["Google Gemini API (google-genai)"]
    Gemini -->|"ProjectAnalysis JSON"| PydanticVal["Pydantic Schema Validation (ai/schemas.py)"]
    PydanticVal --> EvidencePass["Evidence & Conflict Engine (ai/evidence.py)"]
    EvidencePass -->|"Verified ProjectAnalysis"| Branch{"Requested Operation"}
    Branch -->|"POST /api/analyze"| AnalyzeAdapter["app/services/evidence.py + Checklist Mapping"]
    AnalyzeAdapter --> RespAnalyze["AnalyzeResponse JSON"]
    Branch -->|"POST /api/generate-brief"| BriefGen["Brief Builder (ai/brief.py)"]
    BriefGen --> Persist["SQLite Store (ai/clarifications.py)"]
    Persist --> RespBrief["UnifiedProjectBrief JSON + session_id"]
    Client -->|"POST /api/clarifications/answer"| Clarify["Validation & Brief Update (ai/clarifications.py + ai/brief.py)"]
    Clarify --> Persist
    Clarify --> RespClarify["ClarificationAnswerResponse / Updated Brief"]
```

---

## 5. Technology Stack and Verified Versions

Declared in [`requirements.txt`](requirements.txt) and verified inside the local `D:\Projects\backend\venv` environment:

| Layer | Technology / Package | Requirement Spec (`requirements.txt`) | Verified Installed Version |
|---|---|---|---|
| **Language Runtime** | Python | `3.11+` | `Python 3.11.9` |
| **Web Framework** | `fastapi` | `>=0.115.0` | `0.169.0` |
| **ASGI Server** | `uvicorn[standard]` | `>=0.30.0` | `0.58.0` |
| **LLM SDK** | `google-genai` | `google-genai` | `3.12.0` |
| **Data Validation** | `pydantic` | `>=2.0.0` | `2.14.4` |
| **Settings Helpers** | `pydantic-settings` | `pydantic-settings` | `2.16.4` |
| **Environment Loading** | `python-dotenv` | `>=1.0.0` | `1.2.5` |
| **Testing** | `pytest` | `>=8.0.0` | `9.2.0` |
| **JWT Tokens** | `PyJWT` | `>=2.8.0` | `2.15.1` |
| **Password Hashing** | `argon2-cffi` | `>=23.1.0` | `25.1.0` |
| **Email Validation** | `email-validator` | `>=2.0.0` | `2.4.0` |
| **Database** | Python stdlib `sqlite3` | built-in | built-in (`data/briefready_sessions.db`) |

---

## 6. Backend Directory Structure

```text
backend/
├── ai/                                      # Core Gemini extraction, evidence, brief & SQLite engine
│   ├── __init__.py
│   ├── brief.py                             # Deterministic ProjectBrief & deliverables checklist builder
│   ├── clarifications.py                    # Answer validation, guest/user session isolation & SQLite store
│   ├── config.py                            # Settings loaded from environment / .env
│   ├── evidence.py                          # Injection stripping, verbatim quote check, conflict reconciliation
│   ├── extraction.py                        # google-genai client, <client_request> fence & timeout handling
│   ├── main.py                              # Legacy standalone AI FastAPI entrypoint (preserved for AI tests)
│   ├── prompts.py                           # EXTRACTION_PROMPT system instructions
│   └── schemas.py                           # Pydantic v2 models & cross-reference integrity validators
├── app/                                     # Unified FastAPI application
│   ├── __init__.py
│   ├── main.py                              # FastAPI entrypoint, CORS middleware, lifespan DB restore, error handlers
│   ├── config.py                            # JWT, CORS, guest TTL & rate-limit configuration
│   ├── errors.py                            # AppError -> {"error": {"code", "message"}}
│   ├── models.py                            # Endpoint request/response DTOs
│   ├── rate_limit.py                        # Sliding-window in-memory rate limiter
│   ├── routes.py                            # Unified API endpoints (/health, /api/*)
│   ├── auth/
│   │   ├── __init__.py
│   │   ├── dependencies.py                  # get_current_user & get_optional_current_user
│   │   ├── router.py                        # /api/auth/{register,login,me,logout}
│   │   ├── schemas.py                       # Register, login, token & logout schemas
│   │   └── security.py                      # Argon2id password hashing, HS256 JWT & SQLite UserStore
│   ├── services/
│   │   ├── __init__.py
│   │   ├── ai.py                            # Adapter bridging app/routes.py to ai/ pipeline
│   │   └── evidence.py                      # Secondary substring evidence guard for AnalyzeResponse
│   └── (empty legacy Milestone-0 stubs)       # 14 preserved 0-byte stubs in api/, core/, prompts/, schemas/, services/*_service.py
├── evaluation/
│   ├── __init__.py
│   ├── datasets/
│   │   └── benchmark_requests.json          # 40 manually authored benchmark requests (v1.0)
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── benchmark_schema.py              # Benchmark validation schemas
│   ├── evaluator.py                         # Live/mock runner, 429/timeout retry, checkpoint resume & reports
│   ├── metrics.py                           # Deterministic precision/recall/F1, grounding & contradiction metrics
│   ├── run_evaluation.py                    # CLI runner (`python -m evaluation.run_evaluation`)
│   └── reports/                             # Latest live & mock JSON/MD reports and audit analyses
├── tests/                                   # 161 automated pytest tests across AI, auth, guest access & regressions
├── data/                                    # Auto-created local SQLite DB directory (`briefready_sessions.db`)
├── .env                                     # Local environment variables (gitignored)
├── .env.example                             # Placeholder environment template
├── pytest.ini                               # `pythonpath = .`, `testpaths = tests`
├── requirements.txt
└── README.md
```

> **Note:** Fourteen empty (`0`-byte) legacy Milestone-0 placeholder files remain inside `app/api/`, `app/core/`, `app/prompts/`, `app/schemas/`, and `app/services/*_service.py`. They are preserved intentionally and are not imported by any runtime path.

---

## 7. AIML Pipeline Explanation

1. **Untrusted Input Fencing & Gemini Call ([`ai/extraction.py`](ai/extraction.py), [`ai/prompts.py`](ai/prompts.py))**:
   - Escapes literal `<client_request>` tags in user text and wraps the payload in `<client_request>...</client_request>` tags.
   - Calls `google-genai` (`GEMINI_MODEL`) with `response_mime_type="application/json"`, `response_schema=ProjectAnalysis`, `temperature=0.1`, and `GEMINI_REQUEST_TIMEOUT_SECONDS` (default `60.0s`).
   - Raises `TimeoutError` explicitly on socket/deadline timeout without silent mock fallbacks or model switching.
2. **Atomic Extraction & Classification ([`ai/schemas.py`](ai/schemas.py), [`ai/prompts.py`](ai/prompts.py))**:
   - Decomposes requests into atomic `Requirement` items across 9 categories (`feature`, `deliverable`, `deadline`, `constraint`, `design`, `integration`, `technology`, `responsibility`, `other`).
   - Keeps explicitly requested requirements with unspecified sub-details as `confirmed`, while attaching missing/unclear attributes as `unresolved_details` rather than falsely downgrading the parent requirement.
   - Classifies vague/ambiguous items as `unclear` and omitted planning blockers (`MissingInformation`) across 16 `MissingCategory` values.
3. **Evidence Verification & Conflict Reconciliation ([`ai/evidence.py`](ai/evidence.py))**:
   - `_strip_injection_clauses` filters embedded instruction-override directives before substring verification (`verify_evidence_with_report`).
   - Any `Requirement` or `ExplicitExclusion` lacking a verbatim contiguous match in the sanitized original request is rejected and never promoted to `confirmed`.
   - `_reconcile_conflicting_exclusions_and_timelines` and `_reconcile_conflicting_unclear_pairs` detect contradictory requirements (such as offline-only vs real-time cloud sync, static HTML vs server-side database, no accounts vs per-account billing, short launch vs long pre-launch testing, or free downloads vs disabling local saving), keep both sides `unclear` (`priority="high"`), preserve both quotes, and synthesize explicit conflict questions.
   - `_filter_redundant_missing_information` suppresses duplicate or speculative missing fields when requirements/context already supply them.
4. **Structured Brief & Checklist Generation ([`ai/brief.py`](ai/brief.py))**:
   - Builds an editable `ProjectBrief` with `project_overview` (grounded `objectives`, `confirmed_technologies` tracking `original_request` vs `clarification`), `project_timeline`, `confirmed_requirements`, `unclear_requirements`, `missing_information`, deduplicated/topic-grouped `clarification_questions`, and 3-part `scope_boundaries` (`confirmed_inclusions`, `explicit_exclusions`, `pending_confirmation`).
   - `_describe_unresolved_aspect` filters `unresolved_details` with `if not d.resolved` so partially answered child details no longer appear in `what_remains_unclear`.
   - `deliverables_checklist` intentionally includes **only** `confirmed` requirements whose `category` is in `_CHECKLIST_CATEGORIES = {"deliverable", "feature", "integration", "design", "technology"}` (excluding `deadline`, `constraint`, `responsibility`, and `other`).
5. **Deterministic Clarification Validation ([`ai/clarifications.py`](ai/clarifications.py))**:
   - `validate_clarification_answer` classifies submitted answers as `answered`, `needs_follow_up`, or `unresolved` (for example, rejecting `"Soon"` for a deadline and keeping the deadline unresolved with a follow-up question).
   - Preserves original request quotes unchanged in `evidence` while storing client clarification replies separately in `clarification_evidence`, `resolved_clarifications`, and `clarification_history`.

---

## 8. API Endpoint Documentation

All `11` endpoints exposed by [`app/main.py`](app/main.py) were verified directly against `app.openapi()`. Errors follow a unified JSON structure:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable description"
  }
}
```

### Complete Route Matrix

| Method | Path | Access Level (Code vs OpenAPI Security) | Session ID Required? | Summary / Response Model |
|---|---|---|---|---|
| `GET` | `/health` | Public (`security: None`) | No | Liveness check (`HealthResponse`) |
| `POST` | `/api/auth/register` | Public (`security: None`) | No | Register account (`201 UserPublic`) |
| `POST` | `/api/auth/login` | Public (`security: None`) | No | Authenticate & issue Bearer JWT (`TokenResponse`) |
| `GET` | `/api/auth/me` | Protected (`HTTPBearer` required) | No | Current user profile (`UserPublic`) |
| `POST` | `/api/auth/logout` | Protected (`HTTPBearer` required) | No | Stateless client-discard logout (`LogoutResponse`) |
| `POST` | `/api/analyze` | **Public Guest or Optional Bearer** (`HTTPBearer` with `auto_error=False` in OpenAPI) | No | Analyze request -> `AnalyzeResponse` (`ai` rate limit) |
| `POST` | `/api/generate-brief` | **Public Guest or Optional Bearer** (`HTTPBearer` with `auto_error=False` in OpenAPI) | No (returns `gs_*` or user session) | Create `UnifiedProjectBrief` + SQLite session (`ai` rate limit) |
| `POST` | `/api/clarifications/answer` | **Public Guest (`X-Guest-Token` / `guest_token`) or Owner Bearer** (`HTTPBearer` with `auto_error=False` in OpenAPI) | **Yes** | Validate answer -> `ClarificationAnswerResponse` (`clarification` rate limit) |
| `POST` | `/api/generate-brief/updated` | **Public Guest (`X-Guest-Token` / `guest_token`) or Owner Bearer** (`HTTPBearer` with `auto_error=False` in OpenAPI) | **Yes** | Regenerate `UnifiedProjectBrief` (`clarification` rate limit) |
| `GET` | `/api/sessions` | Protected (`HTTPBearer` required) | No | List authenticated user's sessions (`list[SessionSummary]`) |
| `GET` | `/api/sessions/{session_id}` | Protected (`HTTPBearer` required) | **Yes** (path param) | Fetch owned session details (`SessionDetailResponse`) |

> **OpenAPI Note:** Because [`get_optional_current_user`](app/auth/dependencies.py) injects `HTTPBearer(auto_error=False)`, FastAPI's generated OpenAPI specification lists `security: [{"HTTPBearer": []}]` on `/api/analyze`, `/api/generate-brief`, `/api/clarifications/answer`, and `/api/generate-brief/updated` even though unauthenticated guests can call those 4 routes directly without a Bearer header. However, passing a *malformed or invalid* `Authorization: Bearer ...` header fails closed with `401`.

### Request & Response Field Details

- **`GET /health`**: Returns `{"status": "ok"}` (`200`).
- **`POST /api/analyze`**:
  - Body (`AnalyzeRequest`): `{"message": "<trimmed string, 1..5000 chars>"}`.
  - Response (`AnalyzeResponse`): `{"items": [{"field", "value", "status", "evidence"}], "questions": [{"priority": 1..3, "text"}], "checklist": ["..."]}`.
  - Retries once internally on validation/AI error; returns `504 AI_TIMEOUT`, `502 AI_ERROR`, `429 RATE_LIMIT_EXCEEDED`, or `422 VALIDATION_ERROR`.
- **`POST /api/generate-brief`**:
  - Body (`GenerateBriefRequest`): `{"project_request": "<5..15000 chars>", "analysis": <optional ProjectAnalysis>}` (at least one of `project_request` or `analysis` is required).
  - Response (`UnifiedProjectBrief`): Full `ProjectBrief` fields (`session_id`, `editable_fields`, `project_overview`, `project_timeline`, `confirmed_requirements`, `unclear_requirements`, `missing_information`, `clarification_questions`, `clarification_questions_by_topic`, `resolved_clarifications`, `clarification_history`, `deliverables_checklist`, `scope_boundaries`) plus `session_type` (`"guest"` or `"authenticated"`), `guest_token` (also returned in the `X-Guest-Token` response header for guests), and `expires_at` (ISO UTC timestamp for guests, `null` for authenticated users).
- **`POST /api/clarifications/answer`**:
  - Headers / Body (`ClarificationAnswerRequest`): `session_id`, `question_id`, `answer`, and optional `guest_token` (or `X-Guest-Token` HTTP header; header takes precedence when non-empty).
  - Response (`ClarificationAnswerResponse`): `session_id`, `question_id`, `original_question`, `answer`, `status` (`"answered" | "needs_follow_up" | "unresolved"`), `resolved` (`bool`), `linked_item_type`, `linked_item_id`, `linked_item_name`, `updated_item_status`, `follow_up_question`, `reason`, `duplicate_submission`.
- **`POST /api/generate-brief/updated`**:
  - Headers / Body (`UpdateBriefRequest`): `session_id` and optional `guest_token` (or `X-Guest-Token` header for guest sessions).
  - Response (`UnifiedProjectBrief`): Regenerated brief incorporating resolved clarifications while keeping `guest_token: null`.
- **`POST /api/auth/register`** (`201`):
  - Body (`UserRegisterRequest`): `name` (`2..100` chars), `email` (`EmailStr`, normalized lowercase), `password` (`>= 8` chars, `<= 128`, requires at least one letter and one digit).
  - Response (`UserPublic`): `id`, `name`, `email`, `created_at` (never returns password hashes). Returns `409 EMAIL_ALREADY_REGISTERED` on duplicate email.
- **`POST /api/auth/login`** (`200`):
  - Body (`UserLoginRequest`): `email`, `password`.
  - Response (`TokenResponse`): `access_token`, `token_type` (`"bearer"`), `expires_in`, `expires_at`, `user`. Requires `JWT_SECRET_KEY >= 32` bytes (`500 AUTH_CONFIG_ERROR` if unset).
- **`GET /api/auth/me`** (`200`): Requires `Authorization: Bearer <token>`; returns `UserPublic`.
- **`POST /api/auth/logout`** (`200`): Requires `Authorization: Bearer <token>`; returns `LogoutResponse` (`message`, `strategy: "client_discard"`, `token_revoked_server_side: false`). **Note:** The HTTP method is `POST` (not `GET`).
- **`GET /api/sessions`** (`200`): Requires `Authorization: Bearer <token>`; returns `list[SessionSummary]` (`session_id`, `title`, `summary`, `pending_questions_count`, `confirmed_count`, `created_at`, `updated_at`).
- **`GET /api/sessions/{session_id}`** (`200`): Requires `Authorization: Bearer <token>`; returns `SessionDetailResponse` (`session_id`, `user_id`, `original_request`, `analysis`, `initial_brief`, `current_brief`, `clarification_history`), enforcing `403 SESSION_FORBIDDEN` or `404 SESSION_NOT_FOUND`.

---

## 9. Guest Access and Authentication

### Public Guest Workflow (No Login Required)

1. Call `POST /api/generate-brief` without an `Authorization` header.
   - The server creates a guest session ID prefixed with `gs_` (`f"gs_{secrets.token_urlsafe(18)}"`) and generates a random `guest_token` (`secrets.token_urlsafe(32)`).
   - Only a SHA-256 hash (`guest_token_hash`) is persisted in SQLite (`clarification_sessions`); the plaintext token is returned once in `X-Guest-Token` and `UnifiedProjectBrief.guest_token`.
2. Call `POST /api/clarifications/answer` and `POST /api/generate-brief/updated` supplying both `session_id` and `X-Guest-Token: <guest_token>` (or `guest_token` in the request JSON).
   - Constant-time digest comparison (`secrets.compare_digest`) validates ownership. Missing/mismatched tokens or authenticated users attempting to access a guest session fail with `403 SESSION_FORBIDDEN`.
   - Expired guest sessions (`expires_at <= now`, default `24.0` hours via `GUEST_SESSION_TTL_HOURS`) fail with `410 SESSION_EXPIRED`.

### Authenticated Workflow & Token Behavior

- **Password Security**: `UserStore` hashes passwords using `argon2-cffi` (`PasswordHasher`) and runs a dummy verification hash on unknown emails to equalize login timing.
- **JWT Signing**: Requires `JWT_SECRET_KEY` to be configured and **at least 32 bytes long**; otherwise `/api/auth/login` or JWT verification raises `AUTH_CONFIG_ERROR` (`500`).
- **Session Isolation**: Authenticated `/api/sessions` and `/api/sessions/{session_id}` strictly require a valid Bearer JWT (`401` if unauthenticated). Guests cannot list or view user session history, and one user cannot modify or view another user's or a guest's session (`403 SESSION_FORBIDDEN`).
- **Stateless Logout**: `POST /api/auth/logout` operates via `client_discard` (`token_revoked_server_side: false`); there is no server-side token revocation blocklist.

---

## 10. SQLite Persistence and Session Lifecycle

Persistence is implemented across [`ai/clarifications.py`](ai/clarifications.py) (`ClarificationSessionStore`) and [`app/auth/security.py`](app/auth/security.py) (`UserStore`) sharing the SQLite file configured by `BRIEFREADY_DB_PATH` (default: `D:\Projects\backend\data\briefready_sessions.db`):

1. **`users`**: `id` (`PRIMARY KEY`), `name`, `email` (`UNIQUE`), `password_hash`, `created_at`.
2. **`clarification_sessions`**: `session_id` (`PRIMARY KEY`), `user_id` (`TEXT`), `owner_type` (`'guest'` or `'authenticated'`), `guest_token_hash`, `expires_at`, `original_request`, `analysis_json`, `initial_brief_json`, `current_brief_json`, `question_registry_json`, `created_at`, `updated_at`.
3. **`clarification_answers`**: `id` (`PRIMARY KEY AUTOINCREMENT`), `session_id` (foreign key `ON DELETE CASCADE`), `question_id`, `original_question`, `answer`, `status`, `resolved`, `linked_item_type`, `linked_item_id`, `linked_item_name`, `source_requirement_id`, `source_requirement`, `follow_up_question`, `reason`, `answered_at`.

**Lifecycle Events (`lifespan` in [`app/main.py`](app/main.py)):**
- On startup: ensures tables/columns exist (`ensure_initialized()`), loads all sessions into the in-memory session cache (`load_all_sessions()`), and purges expired guest sessions (`purge_expired_guest_sessions()`) while leaving authenticated sessions untouched.
- On every brief creation, clarification submission, and brief regeneration: persists updated JSON state and answer history atomically inside a thread-locked SQLite transaction (`sqlite3.connect(..., check_same_thread=False)`).

---

## 11. Environment Variables

All environment variables are defined in [`.env.example`](.env.example) and read in [`ai/config.py`](ai/config.py) and [`app/config.py`](app/config.py):

| Variable | Required? | Default | Where Used | Description |
|---|---|---|---|---|
| `GEMINI_API_KEY` | **Yes** (live AI & live eval) | `None` | `ai/config.py`, `app/config.py` | Google Gemini API key (placeholder only in `.env.example`). |
| `GEMINI_MODEL` | **Yes** (live AI & live eval) | `None` | `ai/config.py`, `app/config.py` | Gemini model ID (for example `gemini-3.1-flash-lite`). |
| `JWT_SECRET_KEY` | **Yes** (for `/api/auth/*` login & Bearer validation) | `""` | `app/config.py`, `app/auth/security.py` | HMAC signing key; **must be at least 32 bytes long**. |
| `BRIEFREADY_DB_PATH` | Optional | `data/briefready_sessions.db` (resolved under backend root) | `ai/config.py`, `ai/clarifications.py`, `app/auth/security.py` | Path to the SQLite database file. |
| `GEMINI_REQUEST_TIMEOUT_SECONDS` | Optional | `60.0` | `ai/config.py`, `ai/extraction.py`, `evaluation/evaluator.py` | Per-call HTTP timeout (`> 0`) for Gemini requests. |
| `AI_TIMEOUT_SECONDS` | Optional | Matches `int(GEMINI_REQUEST_TIMEOUT_SECONDS)` (`60`) | `app/config.py`, `app/routes.py` | Route-level asyncio timeout in seconds (`504 AI_TIMEOUT`). |
| `FRONTEND_ORIGIN` | Optional | `http://localhost:5173` | `ai/config.py`, `app/config.py`, `app/main.py` | Comma-separated CORS origins (`*` is rejected with credentialed CORS). |
| `GUEST_SESSION_TTL_HOURS` | Optional | `24.0` | `app/config.py`, `app/services/ai.py` | Guest session lifetime in hours (`> 0`). |
| `RATE_LIMIT_ENABLED` | Optional | `true` | `app/config.py` | Enables/disables `SlidingWindowRateLimiter` (`0`, `false`, `no`, `off` disable). |
| `RATE_LIMIT_AI_PER_MINUTE` | Optional | `20` | `app/config.py`, `app/routes.py` | Per-minute limit per IP/user on `/api/analyze` and `/api/generate-brief`. |
| `RATE_LIMIT_CLARIFICATION_PER_MINUTE` | Optional | `60` | `app/config.py`, `app/routes.py` | Per-minute limit per IP/user on `/api/clarifications/answer` and `/api/generate-brief/updated`. |
| `JWT_ALGORITHM` | Optional | `HS256` | `app/config.py` | Allowed algorithms: `HS256`, `HS384`, `HS512`. |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Optional | `60` | `app/config.py` | JWT expiration window in minutes (`> 0`). |
| `EVALUATION_REQUEST_INTERVAL_SECONDS` | Optional (eval only) | `4.5` | `ai/config.py`, `evaluation/evaluator.py` | Sequential delay between live Gemini evaluation requests. |
| `EVALUATION_MAX_RETRIES` | Optional (eval only) | `3` | `ai/config.py`, `evaluation/evaluator.py` | Bounded retry count on HTTP `429` or timeout during live eval. |
| `EVALUATION_BASE_BACKOFF_SECONDS` | Optional (eval only) | `5.0` | `ai/config.py`, `evaluation/evaluator.py` | Exponential backoff base delay for live evaluation retries. |
| `EVALUATION_MAX_BACKOFF_SECONDS` | Optional (eval only) | `60.0` | `ai/config.py`, `evaluation/evaluator.py` | Exponential backoff cap for live evaluation retries. |
| `APP_NAME` | Template metadata | `BriefReady` | `.env.example` | Informative label included in `.env.example`. |

> **Security Reminder:** Never commit `.env`, real Gemini keys, or production JWT secrets. Keep only placeholders in `.env.example`.

---

## 12. Windows PowerShell Installation Instructions

```powershell
# 1. Enter backend root
cd D:\Projects\backend

# 2. Verify Python 3.11+
python --version

# 3. Create virtual environment
python -m venv venv

# 4. Activate virtual environment (optional if calling .\venv\Scripts\ directly)
.\venv\Scripts\Activate.ps1

# 5. Install dependencies
.\venv\Scripts\pip.exe install -r requirements.txt

# 6. Create .env from template and insert real values for:
#    - GEMINI_API_KEY
#    - GEMINI_MODEL (e.g. gemini-3.1-flash-lite)
#    - JWT_SECRET_KEY (>= 32 bytes for authenticated routes)
Copy-Item .env.example .env
```

---

## 13. Application Startup Instructions

Run the unified FastAPI application from `D:\Projects\backend`:

```powershell
.\venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Quick liveness check in another PowerShell window:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/health -Method Get
```

Expected response: `{"status": "ok"}`.

*(If port `8000` is already bound locally by another instance, launch on an alternate port such as `--port 8015`. Legacy [`ai/main.py`](ai/main.py) remains unauthenticated for direct AI test compatibility and should not be exposed as the production entrypoint.)*

---

## 14. Swagger and OpenAPI URLs

When running on `127.0.0.1:8000`:

- **Swagger UI**: `http://127.0.0.1:8000/docs`
- **ReDoc**: `http://127.0.0.1:8000/redoc`
- **OpenAPI JSON Schema**: `http://127.0.0.1:8000/openapi.json`

---

## 15. Testing Instructions

Run the complete automated pytest suite from `D:\Projects\backend`:

```powershell
.\venv\Scripts\pytest.exe -v
```

- **Latest Verified Result (after final bug fix)**: **`161 passed in 44.12s`** (`0` failed, `0` skipped, exit code `0`).
- **Isolation Guarantees ([`tests/conftest.py`](tests/conftest.py))**: Uses mocked Gemini client responses, an isolated temporary SQLite database per test (`tmp_path`), rate-limiter resets, and a test-scoped `JWT_SECRET_KEY`, so running `pytest` makes zero live Gemini calls and leaves production/local databases untouched.

---

## 16. AI Evaluation Instructions

Entrypoint: [`evaluation/run_evaluation.py`](evaluation/run_evaluation.py) running against the 40-case benchmark dataset [`evaluation/datasets/benchmark_requests.json`](evaluation/datasets/benchmark_requests.json) (`39` scored requests + `1` expected validation rejection).

### Offline Mock Evaluation (Wiring & Metric Check Only)

```powershell
.\venv\Scripts\python.exe -m evaluation.run_evaluation --mode mock
```

- Uses deterministic synthetic outputs matching ground truth to verify pipeline and metric code paths (`mock_report_<TIMESTAMP>.{json,md}` and `latest_mock_report.{json,md}`).
- **Mock results do NOT measure real Gemini extraction accuracy.**

### Live Gemini Evaluation (`--mode live`, Default)

> **Quota Notice:** Sends real requests to Google Gemini (`40` cases, consuming ~`175K` total tokens on a full run). Requires valid `GEMINI_API_KEY` and `GEMINI_MODEL`.

```powershell
.\venv\Scripts\python.exe -m evaluation.run_evaluation --mode live
```

Supported CLI options:
- `--category <name>` or `--test-id <id>`: Runs a subset (marks the report `PROVISIONAL`).
- `--resume` / `--resume-file <path>`: Reuses compatible completed cases from `evaluation/reports/live_checkpoint.json` (checks model and dataset fingerprint `c3058343bc5669e7`).
- `--request-interval <sec>` / `--max-retries <n>`: Overrides sequential delay (`4.5s`) and retry count (`3`).
- `--output-dir <path>`: Overrides `evaluation/reports`.

---

## 17. Verified Evaluation Results

All tests and evaluations reported below were executed **locally** (no cloud deployment or remote staging test has been run):

### A. Mock AI Evaluation (Verified After Final `ai/brief.py` Fix)

Source: [`evaluation/reports/latest_mock_report.md`](evaluation/reports/latest_mock_report.md) (`2026-12-28T05:45:59.648752+00:00`, `mode: mock_dry_run`):

- **Coverage**: `40 / 40` succeeded (`39` scored, `1` expected rejection, `0` failed)
- **Extraction Precision / Recall / F1**: `1.0000 / 1.0000 / 1.0000`
- **Classification Status / Category Accuracy**: `1.0 / 1.0`
- **Missing-Information F1**: `1.0000`
- **Evidence Grounding & Quote Validity**: `1.0000 / 1.0000`
- **Hallucination Rate**: `0.0000`
- *(Synthetic mock dry-run only; validates wiring and metric logic, not Gemini reasoning.)*

### B. Live 40-Case Gemini Benchmark (Pre-Final `ai/brief.py` 2-Line Edit)

Source: [`evaluation/reports/latest_live_report.json`](evaluation/reports/live_report_20261228T034042Z.json) (`2026-12-28T03:40:42.816131+00:00`, model `gemini-3.1-flash-lite`, `ai/extraction.py` and `ai/prompts.py` unchanged since this run):

- **Coverage**: `40 / 40` cases executed (`39` scored, `1` expected rejection, `0` API failures, `0` retries, `0` timeouts)
- **Extraction Precision / Recall / F1**: `0.9899 / 0.9963 / 0.9927` (`0` duplicate requirements)
- **Classification Status / Category Accuracy**: `0.9796 / 0.9106`
- **Missing-Information Precision / Recall / F1**: `0.6180 / 0.8932 / 0.6581`
- **Evidence Quote Validity / Expected Recall / Grounding**: `1.0000 / 1.0000 / 1.0000` (`0` rejected evidence items)
- **Contradiction Detection (`5` cases)**: `1.0000` (`100%`)
- **Clarification No-Duplicate / Forbidden Avoidance / Topic Coverage**: `1.0000 / 1.0000 / 0.5966`
- **Hallucination Rate**: `0.0079` (`0.79%`)
- **Brief Completeness**: `1.0000` (`100%`)
- **Latency (`40` cases)**: Average `2,565.17 ms`, P50 `2,199.04 ms`, P95 `4,725.05 ms`, Max `8,135.73 ms`
- **Token Usage (`39` cases with metadata)**: `175,235` total (`151,901` prompt + `23,334` candidate)
- *(Note: The 40-case `--mode live` benchmark has not yet been re-run after the 2-line partial-clarification fix in [`ai/brief.py`](ai/brief.py#L552-L557).)*

### C. Local Live Server Workflow Verification (Post-Final Fix, Isolated Port `8015`)

Verified locally against `uvicorn app.main:app --host 127.0.0.1 --port 8015` using a temporary SQLite database, `JWT_SECRET_KEY`, and live Gemini API (`gemini-3.1-flash-lite`):

- `GET /health` -> `200 OK` (`{"status":"ok"}`)
- `GET /docs` & `GET /openapi.json` -> `200 OK` (`11` routes exposed)
- `POST /api/auth/register` -> `201`, `POST /api/auth/login` -> `200`, `GET /api/auth/me` -> `200`, `POST /api/auth/logout` -> `200` (no password hashes leaked)
- `GET /api/sessions` -> `401` for unauthenticated guest, `200 []` for authenticated user
- `POST /api/analyze` -> `200 OK` (`3,640.61 ms`, `7` grounded items)
- `POST /api/generate-brief` -> `200 OK` (`gs_` guest session + `X-Guest-Token`; authenticated user blocked with `403` when accessing guest session)
- `POST /api/clarifications/answer` & `POST /api/generate-brief/updated` -> `200 OK` (`q-3` resolved and removed, wrong `X-Guest-Token` rejected with `403`)

---

## 18. Known Limitations

1. **Single-Process Persistence & Rate Limiter**: `ClarificationSessionStore` maintains an in-memory session dict alongside SQLite (`sqlite3`), and `SlidingWindowRateLimiter` stores request timestamps in process memory. Multi-worker (`--workers > 1`) or multi-node deployments are not supported without moving state to shared storage (e.g., PostgreSQL + Redis).
2. **`JWT_SECRET_KEY` Prerequisite**: Authenticated endpoints require `JWT_SECRET_KEY` (`>= 32` bytes). Launching directly with a `.env` file that omits `JWT_SECRET_KEY` causes `/api/auth/login` to return `500 AUTH_CONFIG_ERROR` while guest routes remain usable.
3. **Stateless JWT Logout**: `POST /api/auth/logout` uses `client_discard` (`token_revoked_server_side: false`) with no server-side revocation blocklist.
4. **Checklist Category Filtering**: `deliverables_checklist` in [`ai/brief.py`](ai/brief.py) only generates checklist entries for `confirmed` items whose category is in `{"deliverable", "feature", "integration", "design", "technology"}` (`deadline`, `constraint`, `responsibility`, and `other` items are omitted from the deliverable checklist).
5. **Missing-Info Over-Generation & Topic Coverage**: On the 40-case live benchmark, missing-information precision was `0.6180` (`61.80%`) and expected clarification topic coverage was `0.5966` (`59.66%`); human review remains essential for nuanced project scoping.
6. **Legacy Stubs & Standalone AI Entrypoint**: 14 empty (`0`-byte) Milestone-0 stub files remain inside `app/` and unauthenticated [`ai/main.py`](ai/main.py) remains preserved for legacy AI unit tests; production runs must target `app.main:app`.

---

## 19. Future Improvements

- Migrate SQLite user and session storage to PostgreSQL and replace in-memory rate limiting with a distributed store for multi-worker scaling.
- Add server-side JWT revocation / refresh-token rotation if strict server-enforced session termination on logout is required.
- Re-run `--mode live` across all 40 cases after milestone refinements and extend evaluation coverage to multi-turn clarification updates.
- Refine missing-information precision (`0.6180`) and expected clarification topic coverage (`0.5966`), and optionally expand `deliverables_checklist` category handling if non-deliverable constraints should appear as checklist items.
- Remove the 14 unused Milestone-0 empty stub files in `app/` once all team references are retired.
