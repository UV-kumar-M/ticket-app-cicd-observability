# Feature Specification: AI Triage and Streaming Support Assistant

**Feature Branch**: `002-ai-triage-streaming`

**Created**: 2026-12-08

**Status**: Implemented (local verification complete)

**Input**: User description: "Add Day 14 AI Triage and Streaming Assistant features on top of the existing FastAPI + React ticket app: PII masking before external LLM calls; versioned triage prompt and schema validation; authenticated AI triage endpoint with timeout/retry/graceful fallback; ticket category plus override audit logging; authenticated streaming chat endpoint; React UI for AI triage suggestions and a streaming support assistant; offline evaluation of validity, accuracy, token usage and latency; automated tests covering all new behavior while preserving the existing suite."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Protect personal data in every AI request (Priority: P1)

A support user submits ticket content or a chat message that happens to contain a customer's email address or phone number. Before any of that text leaves the organization for an external AI service, the system replaces those identifiers with neutral placeholders so the external provider never receives the raw contact details.

**Why this priority**: Leaking personal data to a third-party service is a compliance and trust failure that no amount of AI usefulness can offset. This control must exist before any AI feature is exposed.

**Independent Test**: Submit identical content containing an email address, several phone-number formats, and text without any PII. Inspect the outbound AI request and confirm the email and phones appear only as `[EMAIL]` / `[PHONE]` placeholders while ordinary text is unchanged.

**Acceptance Scenarios**:

1. **Given** ticket content containing one or more email addresses, **When** the content is prepared for an external AI service, **Then** every email address is replaced with `[EMAIL]`.
2. **Given** content containing phone numbers in common formats (spaces, dashes, parentheses, country prefixes), **When** the content is prepared for an external AI service, **Then** every phone number is replaced with `[PHONE]`.
3. **Given** content with no email addresses or phone numbers, **When** it is prepared for an external AI service, **Then** it is passed through unchanged.
4. **Given** a chat message containing PII, **When** it is streamed to the assistant, **Then** the outbound request contains only masked values.

---

### User Story 2 - Get an AI triage suggestion while creating a ticket (Priority: P1)

An authenticated user or agent drafts a ticket and asks the system for an AI suggestion. The system proposes a category, a priority, and a ready-to-send suggested reply. The user can accept all suggestions with one action, or change any of the three fields before saving. The ticket is always saved with the user's final choices.

**Why this priority**: This is the core user-facing value of the feature: faster, more consistent triage without taking control away from the person creating the ticket.

**Independent Test**: On the ticket creation form, enter a title and description, trigger the AI suggestion, observe all three suggested values, accept them, and confirm the saved ticket matches. Repeat and edit all three values before saving to confirm overrides are honored.

**Acceptance Scenarios**:

1. **Given** a valid title and description, **When** the user requests a suggestion, **Then** the system returns a category from `it`, `access`, `billing`, `hr`, `facilities`, a priority from `low`, `medium`, `high`, `critical`, and a suggested reply.
2. **Given** a returned suggestion, **When** the user accepts it without edits, **Then** the created ticket stores the suggested category, the chosen priority, and the suggested reply.
3. **Given** a returned suggestion, **When** the user edits the category, priority, or reply, **Then** the created ticket stores the edited values, while the originally suggested category and priority remain available for audit (the reply is stored as the final, possibly edited text).
4. **Given** the user never requests a suggestion, **When** the ticket is created, **Then** the ticket is saved with the default category `general` and no AI attribution.
5. **Given** the user is not authenticated, **When** they attempt to request a suggestion, **Then** the request is rejected.

---

### User Story 3 - Ask the streaming support assistant (Priority: P2)

An authenticated user opens a support assistant panel and types a question. The answer appears progressively, token by token, in the panel instead of arriving as one delayed block, and the user can see when the response is complete.

**Why this priority**: The assistant is valuable on its own and makes long answers feel responsive, but it depends on the same safe AI plumbing as triage.

**Independent Test**: Send a chat message in the assistant panel and observe multiple incremental updates before the completion signal, with the final text matching a coherent answer.

**Acceptance Scenarios**:

1. **Given** an authenticated user and a non-empty message, **When** they send it, **Then** the assistant response is delivered as a sequence of incremental text chunks followed by a clear completion.
2. **Given** a multi-message conversation, **When** the user sends a follow-up, **Then** the assistant receives the conversation context and continues coherently.
3. **Given** the assistant cannot produce a response, **When** the stream ends, **Then** the user sees a readable fallback message rather than a broken or silent panel.
4. **Given** the user is not authenticated, **When** they attempt to use the assistant, **Then** the request is rejected.

---

### User Story 4 - Keep working when the AI service misbehaves (Priority: P2)

When the external AI service is slow, unavailable, or returns unusable output, the user still gets a clear, usable outcome. Triage falls back to a safe manual default, and chat ends with an apology-style fallback message instead of an error or a hang.

**Why this priority**: Reliability determines whether users trust the feature. A predictable fallback preserves the ticket workflow even during provider outages.

**Independent Test**: Simulate a provider timeout, a transient provider error, and a malformed AI response. Confirm triage returns the manual-triage default without an error page and that chat still terminates cleanly.

**Acceptance Scenarios**:

1. **Given** the AI provider does not answer within the allowed response window, **When** a triage suggestion is requested, **Then** the user receives a manual-triage fallback with category `general`, priority `medium`, and a non-empty suggested reply, and no error is shown.
2. **Given** the AI provider returns malformed or unparseable output, **When** a triage suggestion is requested, **Then** the system retries once before returning the manual-triage fallback.
3. **Given** a transient provider error, **When** a suggestion is requested, **Then** the system retries once and succeeds or falls back gracefully.
4. **Given** a provider failure mid-stream, **When** the assistant is used, **Then** the user receives a readable fallback message and the stream closes normally.
5. **Given** any of the above failures, **When** the ticket is created, **Then** ticket creation still succeeds.

---

### User Story 5 - Audit AI advice versus human decisions (Priority: P3)

A support lead reviews how AI suggestions compare with the choices people actually make, so they can measure whether the AI is helping or being overridden.

**Why this priority**: Without an audit trail the team cannot evaluate the feature or justify continued investment, but it is secondary to delivering the working experience.

**Independent Test**: Create tickets that accept and reject AI suggestions, then inspect the recorded audit information for both.

**Acceptance Scenarios**:

1. **Given** an AI suggestion is shown, **When** the ticket is created, **Then** the record contains the suggested category and priority, the final category and priority, whether the user overrode the suggestion, and which source produced the suggestion.
2. **Given** the user accepted the suggestion unchanged, **When** the ticket is recorded, **Then** it is marked as not overridden.
3. **Given** the user changed the category or priority, **When** the ticket is recorded, **Then** it is marked as overridden and both the suggested and final values are retained.
4. **Given** triage fell back to manual defaults, **When** the ticket is recorded, **Then** the source indicates manual triage.

---

### User Story 6 - Evaluate AI triage quality offline (Priority: P3)

A maintainer runs an offline evaluation over a fixed set of synthetic tickets, including tickets containing PII, and receives a report of output validity, category accuracy, token usage, and latency.

**Why this priority**: The evaluation provides objective evidence that the feature meets its quality bar before release and gives a repeatable baseline for prompt changes.

**Independent Test**: Run the evaluation with a working provider configuration and confirm it reports the four required measures over all 20 sample tickets, including PII samples.

**Acceptance Scenarios**:

1. **Given** the synthetic ticket set, **When** the evaluation runs, **Then** it processes all 20 tickets and reports structured-output validity, category accuracy, token usage, and latency.
2. **Given** the evaluation completes, **When** results are compared with the thresholds, **Then** it clearly states whether validity is at least 95% and category accuracy is at least 80%.
3. **Given** the synthetic set, **Then** it includes tickets containing email addresses and phone numbers so masking can be exercised.
4. **Given** the provider is unavailable, **When** the evaluation runs, **Then** it reports the failure and exits with a non-success status rather than silently reporting misleading scores.

---

### Edge Cases

- Ticket text or a chat message consists only of an email address or phone number; masking must not produce empty output.
- Very long ticket descriptions or conversations exceed a practical input size; the system must not crash or truncate silently in a way that loses the whole request.
- AI output includes extra fields, wraps JSON in prose or code fences, uses an unsupported category or priority, or omits `suggested_reply`; the system retries once and then falls back.
- The AI provider key is missing or invalid; triage and chat degrade to fallback behavior instead of failing to start.
- The provider returns a valid category that the user does not want; the user must always be able to choose any allowed category or priority.
- The ticket form is submitted while a suggestion request is still in flight; duplicate submissions or late suggestions must not overwrite the user's final input.
- The user closes the assistant panel or navigates away mid-stream; the connection must be abandoned cleanly without backend errors.
- An employee and an agent both use the assistant; authorization rules from the existing application continue to apply.
- The manual fallback category `general` is outside the AI-suggested category set; the system must accept it as a stored ticket category while never offering it as an AI suggestion.

## Requirements *(mandatory)*

### Functional Requirements

**Privacy and content handling**

- **FR-001**: The system MUST mask every email address in ticket titles, ticket descriptions, and chat messages with the literal placeholder `[EMAIL]` before that content is sent to any external AI service.
- **FR-002**: The system MUST mask every phone number in the same content with the literal placeholder `[PHONE]` before external transmission, covering common separators and international prefixes.
- **FR-003**: The system MUST leave non-PII text unchanged when masking.
- **FR-004**: The system MUST NOT transmit raw ticket or chat content to an external AI service from any AI feature path.

**Triage suggestion**

- **FR-005**: Authenticated users MUST be able to request an AI triage suggestion for a ticket title and description.
- **FR-006**: A triage suggestion MUST contain exactly a category from `it`, `access`, `billing`, `hr`, `facilities`; a priority from `low`, `medium`, `high`, `critical`; and a non-empty suggested reply.
- **FR-007**: The system MUST reject AI output that does not satisfy the required structure or allowed values by retrying once and then using the fallback.
- **FR-008**: Triage requests MUST stop waiting for the AI provider after 12 seconds and proceed to fallback behavior.
- **FR-009**: When AI output is malformed, unavailable, or times out, the system MUST return category `general`, priority `medium`, a non-empty suggested reply, and a source of `manual triage`, without returning an error to the user or crashing.
- **FR-010**: Unauthenticated requests for a triage suggestion MUST be rejected according to the application's existing authentication behavior.

**Ticket category and audit**

- **FR-011**: Every ticket MUST have a category, defaulting to `general` when none is supplied.
- **FR-012**: Users MUST be able to accept the suggested category, priority, and reply, or edit any of them before the ticket is saved.
- **FR-013**: The system MUST record, for each ticket created with AI involvement, the suggested category, suggested priority, final category, final priority, whether the suggestion was overridden, and the triage source.
- **FR-014**: A ticket created without requesting AI help MUST remain usable and MUST default to category `general`.
- **FR-015**: The ticket creation experience MUST continue to enforce the application's existing authentication and ownership rules.

**Streaming assistant**

- **FR-016**: Authenticated users MUST be able to send a chat message and receive the assistant response as incremental text over a single long-lived response.
- **FR-017**: The system MUST mask PII in chat content before it is sent to the external AI service.
- **FR-018**: The assistant MUST receive the preceding conversation context when continuing a conversation.
- **FR-019**: If the provider fails before or during streaming, the system MUST end the response with a readable fallback message and close cleanly.
- **FR-020**: Unauthenticated requests to the assistant MUST be rejected according to the application's existing authentication behavior.

**Evaluation and quality**

- **FR-021**: The repository MUST include a fixed set of 20 synthetic tickets, including at least one ticket containing an email address and at least one containing a phone number.
- **FR-022**: An offline evaluation MUST run the triage flow over all 20 synthetic tickets and report structured-output validity, category accuracy, token usage, and latency.
- **FR-023**: The evaluation MUST report success against the thresholds of at least 95% structured-output validity and at least 80% category accuracy.
- **FR-024**: The version of the triage instructions used by the system MUST be identifiable and stored with the product so that behavior can be traced to a specific prompt revision.

**Test coverage**

- **FR-025**: Automated tests MUST cover PII masking, triage schema acceptance and retry, timeout/error fallback to `manual triage`, override audit logging, and streaming chat behavior.
- **FR-026**: All pre-existing automated tests MUST continue to pass without modification to their expected behavior.

### Key Entities

- **Ticket**: A support request with title, description, category (default `general`), priority, and ownership. Gains an AI-related audit record when created with assistance.
- **Triage Suggestion**: The AI (or fallback) advice for a ticket: category, priority, suggested reply, source (`AI` or `manual triage`).
- **Triage Audit Record**: The comparison between suggestion and final ticket values: suggested category, suggested priority, final category, final priority, overridden flag, and triage source.
- **Chat Message**: A user or assistant turn in a support conversation, including role and content, accepted only from authenticated users. Only the `user` and `assistant` roles are accepted; the system prompt is server-owned and client-supplied `system` turns are rejected.
- **Synthetic Ticket**: A fixed evaluation sample with title, description, and the expected category used to score accuracy.
- **Prompt Revision**: A versioned, human-readable set of triage instructions that identifies the behavior currently in use.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of sampled outbound AI content contains no unmasked email address or phone number, verified across ticket triage and chat paths.
- **SC-002**: At least 95% of AI triage responses over the 20-ticket synthetic set conform to the required structure and allowed values, including after the single retry.
- **SC-003**: At least 80% of AI triage responses over the synthetic set match the expected category.
- **SC-004**: A triage request never keeps the user waiting more than 12 seconds before a usable result (suggestion or fallback) is shown.
- **SC-005**: 100% of simulated timeout, malformed-output, and provider-error cases produce a usable `manual triage` result with category `general` and priority `medium`, with zero unhandled errors.
- **SC-006**: Assistant responses visibly begin arriving incrementally and complete with an explicit end-of-response signal in 100% of successful streaming sessions.
- **SC-007**: 100% of tickets created with AI assistance expose an audit record that correctly identifies accepted versus overridden suggestions.
- **SC-008**: The full automated test suite, including all pre-existing tests, passes with zero failures.
- **SC-009**: The offline evaluation completes over all 20 synthetic tickets and reports validity, accuracy, token usage, and latency in a single run.

## Assumptions

- The external AI provider is an OpenAI-compatible chat service; provider credentials and model selection are deployment configuration, not part of the user experience.
- Triage accepts at most one retry after the initial attempt; a second failure triggers fallback.
- The 12-second window applies to the AI call as a whole (including the retry budget) from the user's perspective: once it elapses, fallback is returned.
- The suggested reply is advisory text shown to the user; it is not automatically sent to a customer by this feature.
- The audit comparison covers category and priority only; the suggested reply is stored as the final (possibly user-edited) text and no separate copy of the original AI reply is retained.
- The manual fallback category `general` is a valid ticket category but is never proposed by the AI as a suggestion.
- Chat conversations are scoped to a single open panel session in the browser; server-side persistence of chat history is out of scope unless the existing application already provides it.
- Both employees and agents may request triage suggestions and use the assistant, subject to the application's existing authorization rules.
- AI assistance is optional; users can complete every existing ticket workflow without invoking it.
- Evaluation expects a reachable provider during a scored run; when the provider is unreachable, reporting a failed run is preferable to producing misleading metrics.
- Token usage and latency are reported as raw measurements and aggregates over the synthetic set; they are not hard release gates.
