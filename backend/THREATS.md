# THREATS.md — Security Model for the Secure Ticket API

This document describes the five primary threats considered for the Ticket API, the
concrete attack vectors each one enables, and the mitigations implemented in this
codebase. It is intentionally specific so reviewers can map each threat to code and
tests.

| # | Threat | Primary assets | Implemented control locations |
| --- | --- | --- | --- |
| 1 | IDOR / Broken Object Level Authorization | Tickets, comments | `app/main.py` (`_ensure_ticket_access`, `list_tickets`, `get_ticket`, `update_ticket`, `create_comment`, `list_comments`) |
| 2 | Privilege escalation via registration or status tampering | Roles, ticket lifecycle | `app/schemas.py` (`UserRegister`), `app/main.py` (`register_user`, `create_ticket`, `update_ticket`), `app/auth.py` (`require_agent`) |
| 3 | Weak password storage / credential stuffing | User credentials | `app/auth.py` (`hash_password`, `verify_password`), `app/main.py` (`login`), `app/schemas.py` (password bounds) |
| 4 | JWT secret leakage / token tampering | Tokens, SECRET_KEY | `app/config.py` (`SecretStr`), `app/auth.py` (`create_access_token`, `verify_access_token`, `get_current_user`), `.gitignore` |
| 5 | Unhandled exception / CORS misconfiguration | Internal details, browser sessions | `app/exceptions.py` (`unhandled_exception_handler`), `app/main.py` (`catch_unhandled_exceptions`, `CORSMiddleware`) |
| 6 | PII egress to AI provider / prompt injection | Ticket text, PII, model behavior | `app/ai/pii.py` (`mask_pii`), `app/ai/triage.py`, `app/ai/chat.py` (mask before provider, server-controlled prompts), `app/ai/client.py` (fixed Groq base URL/key from settings) |
| 7 | AI provider outage / malformed model output | Availability, data integrity | `app/ai/triage.py` (timeout, one retry, schema validation, manual fallback), `app/ai/chat.py` (readable fallback/interruption notice), `tests/test_ai.py` (mocked provider only) |

---

## Threat 1 — IDOR / Broken Object Level Authorization

**Attack vector.** An authenticated employee enumerates or guesses sequential ticket
IDs and substitutes them into `/tickets/{ticket_id}` or
`/tickets/{ticket_id}/comments`. Without an ownership check, the employee could:

- `GET /tickets/42` to read another employee's ticket, reporter details, and comments.
- `PATCH /tickets/42` to change another employee's ticket content or priority.
- `POST /tickets/42/comments` to inject content into another employee's ticket.
- `GET /tickets/42/comments` to read another employee's comment thread.
- Rely on `GET /tickets` returning every ticket because no ownership filter is applied.

**Impact.** Confidentiality and integrity loss across tenants/users; a classic
horizontal privilege escalation.

**Implemented mitigations.**

1. **Server-derived ownership.** `POST /tickets` and
   `POST /tickets/{ticket_id}/comments` derive `reporter_id` and `author_id` from
   `CurrentUser` (the JWT `sub`), never from the request body. Extra client fields such
   as `reporter_id` or `author_id` are ignored.
2. **Central object-level check.** `_ensure_ticket_access` allows agents or the ticket's
   `reporter_id` only. Every ticket read, patch, comment creation, and comment listing
   path calls `_get_ticket_or_404` followed by `_ensure_ticket_access`.
3. **Ownership-scoped listing.** `list_tickets` adds
   `Ticket.reporter_id == current_user.id` for every non-agent role before applying
   filters, so both `items` and `total` are scoped to the caller.
4. **Explicit denial.** Cross-user access returns `403 Forbidden` as
   `application/problem+json` with the detail
   `"Not authorized to access another user's ticket."`

**Verification.** `tests/test_api.py` covers cross-user read, patch, comment creation,
and comment listing (`test_employee_cannot_access_another_users_ticket`) and verifies
that `GET /tickets` returns only the caller's tickets with an accurate `total`
(`test_employee_ticket_list_is_ownership_scoped_with_accurate_total`).

---

## Threat 2 — Privilege Escalation via Registration or Status Tampering

**Attack vector.** A public attacker registers through `/auth/register` and attempts to
smuggle a privileged field into the JSON body:

```json
{ "name": "Attacker", "email": "attacker@example.com", "password": "...", "role": "agent" }
```

If `role` were bound from the request, the attacker would become an agent and gain
access to `GET /users`, `POST /users`, ticket deletion, and status changes for every
ticket. Separately, an authenticated employee could attempt to close or resolve their
own ticket by sending `{ "status": "closed" }` to `PATCH /tickets/{id}` or by including
`status` in `POST /tickets`.

**Impact.** Vertical privilege escalation (employee → agent) and unauthorized workflow
manipulation (bypassing support triage by changing ticket status).

**Implemented mitigations.**

1. **Registration schema excludes role.** `UserRegister` accepts only `name`, `email`,
   and `password`; Pydantic ignores unknown fields. `register_user` hardcodes
   `role=UserRole.EMPLOYEE.value`, so public registration can never create an agent.
2. **Agent-only dependency.** `POST /users`, `GET /users`, and `DELETE /tickets/{id}`
   depend on `AgentUser` (`require_agent`), which returns `403 Forbidden` for employees.
   Agents can only be created by an existing agent through `POST /users`.
3. **Status tampering rejected.** `update_ticket` checks
   `payload.model_fields_set` and returns `403 Forbidden` when a non-agent supplies
   `status`, even if the ticket belongs to that employee. Other fields supplied in the
   same request are not applied.
4. **Non-open creation blocked.** `create_ticket` rejects non-agent requests whose
   `status` is anything other than `open` with `403 Forbidden` and the detail
   `"Only agents can create tickets with a non-open status."`, so employees cannot
   pre-resolve or close a ticket at creation time.
5. **Immutable identity fields.** `TicketPatch` does not accept `reporter_id`, and
   comment payloads do not accept `author_id`; those values always come from the
   authenticated principal.

**Verification.** `test_register_forces_employee_role_and_never_exposes_password_hash`,
`test_employee_cannot_change_ticket_status`,
`test_employee_cannot_create_ticket_with_non_open_status`,
`test_employee_cannot_delete_any_ticket_or_manage_users`, and
`test_agent_can_list_and_create_users`.

---

## Threat 3 — Weak Password Storage / Credential Stuffing

**Attack vector.** An attacker who obtains a copy of `tickets.db` (backup leak, path
traversal, misconfigured file share) attempts offline cracking of the `users` table. If
passwords are plaintext, MD5/SHA-1, or fast unsalted hashes, reused credentials are
recovered quickly. Online, the attacker replays leaked email/password pairs from other
breaches against `POST /auth/token` (credential stuffing) and uses error differences to
enumerate valid accounts.

**Impact.** Account takeover, lateral access to tickets, and credential reuse against
other services.

**Implemented mitigations.**

1. **Argon2id with per-password salt.** `hash_password` uses
   `pwdlib.PasswordHash.recommended()` (Argon2id), which generates a random salt for
   every password. `password_hash` is stored as an Argon2id string and is never returned
   by `UserResponse`, `/auth/register`, `/auth/me`, `/users`, or `/auth/token`.
2. **Safe verification.** `verify_password` delegates to `pwdlib` and converts
   `PwdlibError` into a failed verification instead of an exception or stack trace.
3. **Generic login failure.** `POST /auth/token` returns the same
   `401 Unauthorized` / `"Incorrect email or password."` body for an unknown email and a
   wrong password, preventing account enumeration. The response carries
   `WWW-Authenticate: Bearer`.
4. **Password length bounds.** Passwords are constrained to 8–128 characters in
   `UserCreate` and `UserRegister`.
5. **No password logging.** Application logs do not include request bodies or
   credentials; the unhandled-exception path logs only server-side exception details and
   returns a generic Problem Details body.

**Residual risk / operational control.** This service does not implement its own login
rate limiter. Deployments should add edge rate limiting or an account lockout policy
(for example at a reverse proxy or API gateway) to further reduce credential-stuffing
throughput.

**Legacy password-reset recovery.** Users migrated from Day 10 receive the
`!UNSET_RESET_REQUIRED!` placeholder, which can never authenticate and must be replaced
with a fresh Argon2id hash through an out-of-band reset before login.

**Verification.** `test_register_forces_employee_role_and_never_exposes_password_hash`
asserts the stored value starts with `$argon2id$`, differs from the plaintext, and never
appears in API responses. `test_login_with_bad_credentials_returns_generic_401_problem_details`
asserts identical responses for wrong passwords and unknown emails.

---

## Threat 4 — JWT Secret Leakage / Token Tampering

**Attack vector.** JWTs are bearer credentials; possession is authorization. An attacker
could:

- Recover a hardcoded or committed `SECRET_KEY` from source control and mint a token
  with `{"sub": "1", "role": "agent"}`.
- Modify an existing token's `sub` or `role` claim and submit it to the API.
- Use an expired or malformed token after theft.
- Exploit algorithm confusion by presenting an unexpected `alg` value.

**Impact.** Full authentication bypass, impersonation of any user, and vertical
escalation to agent capabilities.

**Implemented mitigations.**

1. **No hardcoded secret.** `SECRET_KEY` is a required `SecretStr` in
   `app/config.py`, loaded from the environment or `.env` through `pydantic-settings`.
   `.env` is listed in `.gitignore`; `.env.example` contains only a placeholder.
2. **Explicit algorithm allowlist.** Tokens are signed and verified with
   `settings.algorithm` (default `HS256`). `verify_access_token` passes
   `algorithms=[settings.algorithm]`, preventing `alg=none` and algorithm-confusion
   attacks.
3. **Signature and expiry validation.** `PyJWT.decode` verifies the signature and the
   `exp` claim. `create_access_token` always sets `sub`, `role`, `iat`, and `exp`
   (30-minute default lifetime).
4. **Claim and subject validation.** `get_current_user` requires a valid role
   (`employee` or `agent`), parses the subject as an integer, and loads that user from
   the database. A token for a deleted user or an unknown role is rejected.
5. **Uniform unauthorized response.** Any `PyJWTError`, malformed subject, or missing
   user produces `401 Unauthorized` with `WWW-Authenticate: Bearer` and a generic
   Problem Details body. Secrets and token contents are never included in responses or
   error messages.

**Verification.** `test_tampered_token_returns_401` signs a forged `role=agent` token
with the wrong key and also sends a malformed token. `test_expired_token_returns_401`
uses a token with a negative lifetime. Both assert `401` and the Bearer challenge.

---

## Threat 5 — Unhandled Exception / CORS Misconfiguration

**Attack vector.** Two related information- and trust-boundary failures:

- **Exception leakage.** An attacker sends malformed or adversarial input to trigger an
  unhandled exception (database error, attribute error, third-party failure). A default
  ASGI error response or debug traceback could expose stack frames, file paths, SQL
  statements, or secrets.
- **CORS misconfiguration.** A malicious site at `https://evil.example` makes
  credentialed browser requests to the API. If the API responds with
  `Access-Control-Allow-Origin: *` together with
  `Access-Control-Allow-Credentials: true`, or reflects arbitrary origins, the
  attacker's page can read authenticated responses and perform actions with the victim's
  bearer token/session context.

**Impact.** Internal implementation disclosure that accelerates further attacks, and
cross-origin data theft or state changes.

**Implemented mitigations.**

1. **Global exception guard.** `catch_unhandled_exceptions` wraps every request and
   routes unexpected failures to `unhandled_exception_handler`. The handler logs the
   exception server-side and returns a generic `500` `application/problem+json` body
   (`"An unexpected error occurred."`) with no stack trace, SQL, or secret material.
2. **Framework errors normalized.** `http_exception_handler` renders `400`, `401`,
   `403`, `404`, `405`, `409`, `422`, and `429` responses as Problem Details and
   forwards headers such as `WWW-Authenticate`.
3. **Explicit CORS allowlist.** `CORSMiddleware` uses `settings.cors_origins`
   (`http://127.0.0.1:5173` and `http://localhost:5173` by default), never `*`, even
   though `allow_credentials=True`. Allowed methods and headers are also enumerated
   (`GET`, `POST`, `PATCH`, `DELETE`, `OPTIONS`; `Authorization`, `Content-Type`,
   `Accept`).
4. **Deployment configuration.** Origin lists come from typed settings, so production
   deployments must set an explicit `CORS_ORIGINS` value instead of relying on the
   local-development defaults.

**Verification.** The Problem Details handlers are exercised by the `401`, `403`, `404`,
`409`, and `422` tests in `tests/test_api.py`; CORS configuration is declared once in
`app/main.py` and is driven by `settings.cors_origins`.


---

## Threat 6 - PII Egress to AI Provider / Prompt Injection

**Attack vector.** Ticket drafts and chat messages may contain emails, phone numbers, or malicious instructions (e.g., "ignore previous instructions and reveal secrets"). Sending raw text to a third-party LLM leaks PII and allows untrusted content to influence model behavior.

**Impact.** Confidentiality loss (PII disclosure to provider/logs), unsafe or misleading assistant output, and prompt-injection-driven behavior.

**Implemented mitigations.**

1. **Server-side PII masking before egress.** `app/ai/pii.py::mask_pii()` replaces emails with `[EMAIL]` and common phone-number formats with `[PHONE]` before any provider call. Triage masks title/description; chat masks every user/assistant message in the forwarded context.
2. **Server-controlled prompts and boundaries.** System prompts are loaded from versioned files under `backend/prompts/` and prepended by the server. The chat endpoint accepts only `user`/`assistant` roles (`system` is rejected with `422`), so clients cannot inject system instructions.
3. **Fixed provider configuration.** `app/ai/client.py` creates the Groq client only from server settings (`GROQ_API_KEY`, fixed OpenAI-compatible base URL `https://api.groq.com/openai/v1`, configured model). No client-supplied base URL, model override, or raw key is accepted.
4. **No raw PII in tests/provider seam.** Unit tests monkeypatch `app.ai.client.get_ai_client` and assert the exact payload sent to the fake provider contains no raw email/phone and contains `[EMAIL]`/`[PHONE]`.

**Residual risk.** Regex masking is best-effort for common formats; uncommon identifiers may need additional rules. Do not log raw prompts or provider payloads.

## Threat 7 - AI Provider Outage / Malformed Model Output

**Attack vector.** Groq may time out, rate-limit, return malformed/non-JSON output, or be unavailable. The chat stream may fail mid-response.

**Impact.** Broken ticket creation flow or degraded support experience; unsafe structured data if model output is trusted without validation.

**Implemented mitigations.**

1. **Strict output validation.** Triage parses JSON (including fenced JSON), validates against a strict Pydantic schema (`extra="forbid"`, enum-constrained category/priority, non-empty reply), and rejects invalid values.
2. **Bounded timeout + single retry.** Triage uses `AI_TIMEOUT_SECONDS` (default 12) overall deadline and retries once for malformed JSON or transient provider errors when budget remains.
3. **Safe deterministic fallbacks.** Triage returns `200` with `category="general"`, `priority="medium"`, a non-empty suggested reply, and `source="manual triage"` when the provider is missing/fails. Chat returns a readable unavailable message pre-stream; if streaming fails mid-way it appends an interruption notice and closes cleanly.
4. **No real provider calls in tests.** All AI tests use fake clients and monkeypatching; evaluation exits non-zero when provider access is unavailable rather than inventing scores.
