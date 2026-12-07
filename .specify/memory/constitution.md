<!--
Sync Impact Report
- Version change: (unfilled template) → 1.0.0
- Modified principles: N/A (initial ratification)
  - [PRINCIPLE_1_NAME] → I. Spec-Driven Delivery (NON-NEGOTIABLE)
  - [PRINCIPLE_2_NAME] → II. Backend Standards
  - [PRINCIPLE_3_NAME] → III. Frontend Standards
  - [PRINCIPLE_4_NAME] → IV. Security & Access Control (NON-NEGOTIABLE)
  - [PRINCIPLE_5_NAME] → V. Quality Gates & Merge Discipline (NON-NEGOTIABLE)
- Added sections:
  - Technology Stack & Constraints (replaces [SECTION_2_NAME])
  - Development Workflow (replaces [SECTION_3_NAME])
  - Governance rules populated (replaces [GOVERNANCE_RULES])
- Removed sections: None
- Templates requiring updates: None (runtime-read templates; no template edits required)
- Follow-up TODOs: None
-->
# Support Ticket App Constitution

## Core Principles

### I. Spec-Driven Delivery (NON-NEGOTIABLE)
- All work MUST follow the sequence: constitution -> specify -> plan -> tasks -> implement.
- Feature implementation MUST NOT begin without the corresponding spec artifacts for that feature.
- Changes to scope or behavior MUST be reflected in the relevant spec artifacts before implementation.
Rationale: A fixed delivery sequence keeps decisions traceable and prevents unreviewed scope drift.

### II. Backend Standards
- Backend code MUST live under `backend/` and use Python 3.14+, FastAPI, Pydantic v2, and
  SQLAlchemy 2.0.
- Database schema changes MUST be managed with Alembic migrations; runtime schema creation via
  `create_all()` is prohibited.
- API error responses MUST conform to RFC 9457 Problem Details.
- Backend code MUST pass `ruff` with no violations before merge.
Rationale: A consistent backend stack and explicit migration/error contracts keep the API
predictable and maintainable.

### III. Frontend Standards
- Frontend code MUST live under `frontend/` and use React 19, TypeScript in strict mode, and Vite.
- All backend communication MUST go through a typed fetch API wrapper; ad-hoc untyped `fetch` calls
  in feature code are prohibited.
- End-to-end tests MUST use Playwright and run against the Microsoft Edge channel on Windows.
Rationale: Strict typing and a single API boundary reduce integration defects and keep UI behavior
verifiable.

### IV. Security & Access Control (NON-NEGOTIABLE)
- Passwords MUST be hashed with Argon2id using `pwdlib`.
- Authentication MUST use HS256 JWT Bearer tokens (PyJWT). Every protected request MUST verify the
  token against the database; token-only trust is prohibited.
- Authorization MUST enforce strict RBAC (employee vs agent) and ticket ownership checks on every
  protected operation.
- Secrets MUST be stored only in `.env` files and MUST NOT be hardcoded or committed to version
  control.
Rationale: Defense-in-depth controls prevent privilege escalation and protect user data.

### V. Quality Gates & Merge Discipline (NON-NEGOTIABLE)
- All unit, API, and end-to-end tests MUST pass before merging.
- Backend automated tests MUST use `pytest` and `httpx`.
- All work MUST be delivered via a feature branch and Pull Request; direct merges that bypass
  required checks are prohibited.
Rationale: Enforced quality gates ensure regressions are caught before reaching the main branch.

## Technology Stack & Constraints

- **Backend (`backend/`)**: Python 3.14+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic,
  PyJWT (HS256), pwdlib (Argon2id), pytest, httpx, ruff.
- **Frontend (`frontend/`)**: React 19, TypeScript (strict), Vite, typed fetch API wrapper,
  Playwright (Microsoft Edge channel on Windows).
- **Data & API**: Alembic is the sole mechanism for schema changes; `create_all()` is forbidden.
  API errors MUST use RFC 9457 Problem Details.
- **Configuration**: Secrets and environment-specific configuration MUST live in `.env` only.
  `.env` files containing secrets MUST NOT be committed.

## Development Workflow

- Follow the spec-driven sequence: constitution -> specify -> plan -> tasks -> implement.
- Implement changes on a feature branch and submit a Pull Request for review.
- A Pull Request MUST NOT be merged until unit, API, and E2E tests pass and linting is clean
  (`ruff` for backend; TypeScript strict checks for frontend).
- Reviewers MUST verify compliance with this constitution, including RBAC/ownership enforcement,
  migration usage, RFC 9457 error shape, and secret handling.

## Governance

- This constitution supersedes conflicting local practices for the Support Ticket App.
- Amendments MUST be made via Pull Request that includes: the proposed change, rationale, version
  bump classification (MAJOR/MINOR/PATCH), and any required migration/rollout notes.
- Versioning policy (semantic):
  - MAJOR: backward-incompatible removal or redefinition of a principle or governance rule.
  - MINOR: new principle/section added or materially expanded guidance.
  - PATCH: clarifications, wording, or non-semantic refinements.
- Compliance review: every Pull Request review MUST confirm adherence to the Core Principles and
  applicable stack constraints. Non-compliance MUST be resolved before merge.
- Runtime development guidance: use this constitution as the authoritative source for project
  constraints; feature specs/plans/tasks MUST align with it.

**Version**: 1.0.0 | **Ratified**: 2026-12-07 | **Last Amended**: 2026-12-07
