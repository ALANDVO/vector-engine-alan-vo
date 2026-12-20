# Product development plan

Each round completes one feature or repair. Future items are planned, not implemented claims.

## Current round

auth-oidc

## Roadmap

### core-skeleton — FastAPI/React skeleton with SQLite persistence and basic API

Status: done

Acceptance:
- FastAPI app starts and serves health endpoint
- React/Vite frontend builds and loads
- SQLite database initializes with schema
- Backend tests pass (pytest)
- Frontend typecheck and build pass

Implementation: `backend/app/main.py`, `backend/app/api/v1/health.py`, `backend/app/core/config.py`, `backend/app/core/database.py`, `backend/requirements.txt`, `frontend/package.json`, `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/index.html`

Tests: `backend/tests/test_health.py`, `frontend/src/__tests__/App.test.tsx`

### auth-oidc — OIDC authentication with Keycloak (PKCE flow)

Status: done

Acceptance:
- Login redirects to Keycloak (authorization URL with PKCE)
- Callback exchanges code for tokens
- Protected endpoints require valid token
- Logout clears session

Implementation: `backend/app/main.py`, `backend/app/auth/routes.py`, `backend/app/auth/service.py`, `backend/app/auth/models.py`, `backend/app/auth/schemas.py`, `backend/.env`, `backend/tests/test_auth.py`

Tests: `backend/tests/test_auth.py::TestPKCEService`, `backend/tests/test_auth.py::TestAuthEndpoints`, `backend/tests/test_auth.py::TestOIDCClient`, `backend/tests/test_auth.py::TestAuthService`

### vector-engine — Vector embedding storage and similarity search

Status: in_progress

Acceptance:
- Store document chunks with embeddings ✅
- Similarity search returns ranked results ✅
- Batch embedding generation endpoint (implemented as /embed and /embed-batch)
- Deterministic offline mode without LLM key (implemented as deterministic_embedding utility)

Implementation: `backend/app/core/embedding.py`, `backend/app/api/v1/vector.py`

Tests: `backend/tests/test_vector.py::test_store_chunk`, `backend/tests/test_vector.py::test_search_chunks`, `backend/tests/test_vector.py::test_deterministic_embedding`, `backend/tests/test_vector.py::test_deterministic_batch_embedding`

### rag-workflow — RAG workflow: ingest, search, generate

Status: planned

Acceptance:
- Ingest documents (text/PDF) with chunking
- Semantic search across corpus
- LLM-backed answer generation (opt-in)

### docker-ci — Dockerfiles, compose.yaml, and CI workflow

Status: planned

Acceptance:
- Backend and frontend Dockerfiles build
- compose.yaml includes Keycloak + DB
- CI runs pytest, npm build/test, docker build

### docs-packaging — README, LICENSE, CHANGELOG, portfolio.json, .env.example

Status: planned

Acceptance:
- README with install/run/test steps
- MIT LICENSE with author
- CHANGELOG with actual changes
- portfolio.json with required fields
- .env.example with blank credentials

---

Alan Vo · [alanvo.net](https://alanvo.net) · [X: @alanvoasi](https://x.com/alanvoasi)
