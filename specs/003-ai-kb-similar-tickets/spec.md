# Feature Specification: Suggest Similar Resolved Tickets (AI Knowledge-Base Search)

**Feature Branch**: `003-ai-kb-similar-tickets`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "Add Suggest Similar Resolved Tickets (AI Knowledge-Base Search) to the Support Desk app: index resolved and closed tickets (title, description, category, resolution comments) into a persistent local vector collection using Gemini embeddings; seed 18 realistic resolved tickets across Authentication/SSO, Network/VPN, Hardware, Billing, Email, and Software Access; expose authenticated similarity search (query text + optional exclude_ticket_id, top 3 results with ticket_id, title, category, status, resolution snippet, and cosine similarity 0.0-1.0) and agent-only reindex; show Top 3 matches with percentage similarity and snippets in CreateTicketForm and TicketDetailView with clickable navigation; include pytest tests with deterministic mocked embeddings, a 10-query manual relevance evaluation (>= 7/10 relevant), and local p95 latency profiling (< 1.5 s p95)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Find an existing answer before submitting a ticket (Priority: P1)

A user drafting a new ticket describes their problem, and the system immediately offers the three most similar past tickets that were already resolved or closed. Each suggestion shows how similar it is as a percentage, along with the beginning of the resolution that fixed it. The user can read the resolution, open the matched ticket when they are allowed to view it, and decide to skip creating a duplicate.

**Why this priority**: Preventing duplicate tickets is the core value of the feature. It reduces queue volume and gives the requester an answer immediately, before any agent time is spent.

**Independent Test**: In the ticket creation form, enter a title and description that closely match one of the seeded resolved tickets (for example, a VPN that disconnects every few minutes). Confirm that three or fewer resolved/closed matches appear with percentage scores and resolution snippets before the ticket is submitted, and that the best match is the relevant seeded ticket.

**Acceptance Scenarios**:

1. **Given** an authenticated user with a partially completed ticket draft, **When** the draft has a meaningful title and description and the similarity check runs, **Then** the form displays up to three matches drawn only from resolved or closed tickets, ordered from most to least similar.
2. **Given** a displayed match, **When** the user reads it, **Then** it shows the matched ticket's identifier, title, category, status, a percentage similarity, and a readable excerpt of its resolution.
3. **Given** a displayed match the user is permitted to open, **When** the user activates it, **Then** the application opens that ticket.
4. **Given** a displayed match the user is not permitted to open, **When** the user views it, **Then** no navigation action is offered and the user is told the ticket belongs to another requester.
5. **Given** that no sufficiently similar resolved ticket exists, **When** the similarity check runs, **Then** the form shows an empty or "no similar resolved tickets" state without blocking ticket submission.
6. **Given** the similarity check is unavailable or slow, **When** it fails or is abandoned, **Then** the user can still create the ticket normally and sees a non-blocking notice.

---

### User Story 2 - Reference past resolutions while working a ticket (Priority: P2)

An agent opens a ticket and sees the three closest previously resolved or closed tickets, including the beginning of each resolution and how similar they are. The agent can jump straight to a matched ticket to reuse the fix or compare details.

**Why this priority**: It shortens handling time and improves consistency by putting proven resolutions next to the ticket being worked, but the draft-time suggestions already deliver standalone value.

**Independent Test**: Open an existing ticket whose description mirrors a seeded issue, confirm three or fewer matches appear excluding the ticket itself, and confirm selecting a match opens that ticket.

**Acceptance Scenarios**:

1. **Given** an authenticated user viewing a ticket, **When** the similar-ticket panel loads, **Then** it shows up to three resolved/closed matches, and the ticket being viewed never appears among them.
2. **Given** a match shown on the ticket detail view, **When** the user activates it, **Then** the application navigates to that ticket if the user may view it; otherwise the match remains readable but not navigable.
3. **Given** a ticket with no comparable resolved history, **When** the panel loads, **Then** it shows a neutral empty state and the rest of the ticket view works unchanged.

---

### User Story 3 - Keep the knowledge base current (Priority: P3)

An agent resolves a ticket and the solution becomes available to future similarity searches, including immediately in the ticket form and detail views. When coverage looks stale or after bulk data changes, an agent can ask the system to rebuild the knowledge base and see how many tickets were indexed.

**Why this priority**: Freshness determines whether the feature stays useful over time, but the first two stories are usable with an initially seeded knowledge base.

**Independent Test**: Substantially change a ticket's resolution, then search with matching wording and confirm the updated resolution text appears. Trigger a rebuild and confirm it completes without duplicate entries and reports a count consistent with the resolved/closed population.

**Acceptance Scenarios**:

1. **Given** a set of resolved and closed tickets, **When** the knowledge base is built or rebuilt, **Then** every eligible ticket contributes its title, description, category, and resolution text exactly once.
2. **Given** an agent-triggered rebuild, **When** it completes, **Then** the agent sees how many tickets were indexed, skipped, or removed.
3. **Given** an employee (non-agent), **When** they attempt to trigger a rebuild, **Then** the request is rejected as not permitted.
4. **Given** a ticket that is resolved or closed, **When** its status or resolution later changes, **Then** subsequent searches reflect the current content without requiring a manual rebuild.
5. **Given** a ticket that is deleted or moved back to an active status, **When** a later search runs, **Then** that ticket no longer appears.

---

### Edge Cases

- The knowledge base is empty or has never been built: searches return no matches rather than an error, and the user interface shows an empty state.
- The query is empty, whitespace-only, or excessively long: the request is rejected with a clear validation message and no partial results.
- `exclude_ticket_id` names a ticket that does not exist, is not in the knowledge base, or is not a number: the exclusion is ignored and valid matches are still returned.
- The excluded ticket would otherwise have been the top match: it is absent from the result list and the remaining matches shift up.
- Fewer than three eligible tickets exist: all eligible matches are returned (one or two), never placeholders or duplicates.
- Two tickets have identical content: both may appear, each with its own identifier, and results remain ordered deterministically.
- A ticket has no resolution comment: it is still eligible using its description and title, and the snippet falls back to the description (with an optional `No resolution recorded:` prefix only when it fits within the 500-character budget).
- Resolution text contains email addresses or phone numbers: those values are masked in indexed content and in displayed snippets.
- The embedding service is unreachable, rate-limited, or times out: the search fails gracefully with a readable notice, existing ticket workflows still succeed, and the failure does not corrupt the knowledge base.
- A rebuild is requested while a ticket is being updated: the index ends in a consistent state, and no ticket is duplicated.
- The application restarts: the knowledge base remains available without re-embedding every ticket.
- A very large or narrowly technical query returns weak matches: low scores are shown honestly rather than inflated, and a score of zero or near zero is permitted.
- The same query is repeated: results and ordering are stable for unchanged data.

## Requirements *(mandatory)*

### Functional Requirements

**Knowledge-base contents and lifecycle**

- **FR-001**: The system MUST index every ticket whose status is resolved or closed and MUST NOT return matches from any other status.
- **FR-002**: Each indexed ticket MUST contribute its title, description, category, status, and resolution text; resolution text MUST be derived from the resolution comments recorded on that ticket, falling back to the ticket description when no resolution comment exists.
- **FR-003**: The knowledge base MUST persist locally across application restarts so that tickets do not need to be re-embedded on every start.
- **FR-004**: The indexed content MUST be refreshed when a ticket becomes resolved or closed, when its resolution text or other indexed fields change, and when a previously indexed ticket is deleted or leaves the resolved/closed statuses.
- **FR-005**: Email addresses and phone numbers MUST be masked in indexed content and in every displayed snippet; no reporter name, reporter email, or other direct personal identifier may appear in a snippet.
- **FR-006**: Displayed resolution snippets MUST be a readable excerpt (at most roughly 500 characters) that ends cleanly with an ellipsis when truncated. When no agent-authored resolution comment or suggested reply exists, the snippet MUST fall back to the ticket description; it MAY include a `No resolution recorded:` prefix only when that prefix fits within the 500-character budget, otherwise it MUST return the description excerpt alone.

**Search behavior**

- **FR-007**: Authenticated users MUST be able to submit free-text query content and receive up to three matches, ordered by similarity from highest to lowest.
- **FR-008**: The search MUST match on meaning rather than exact keyword overlap, so a paraphrased description can find a ticket with different wording.
- **FR-009**: Each match MUST include the matched ticket's identifier, title, category, status, a resolution snippet, and a cosine similarity score constrained to the range 0.0 to 1.0 inclusive.
- **FR-010**: The system MUST accept an optional exclusion for one ticket identifier; the excluded ticket MUST NOT appear in the results, and an unknown exclusion value MUST NOT cause a failure.
- **FR-011**: A search with no eligible matches MUST return an empty result set and MUST NOT be treated as an error.
- **FR-012**: A missing, empty, whitespace-only, or excessive-length query MUST be rejected with a clear validation message.
- **FR-013**: Unauthenticated search requests MUST be rejected according to the application's existing authentication behavior.
- **FR-014**: Search results MUST be limited to the exact match fields in FR-009. A masked resolution snippet may be shown for a ticket the caller cannot open, but that disclosure MUST NOT include reporter identity, comments, or any other ticket content; the feature MUST NOT widen access beyond that disclosed match shape.
- **FR-015**: A failed similarity search MUST NOT prevent ticket creation, ticket viewing, ticket updates, or comment posting.

**Rebuild and coverage**

- **FR-016**: Agents MUST be able to trigger a full rebuild of the knowledge base; employees MUST be denied.
- **FR-017**: A rebuild MUST be idempotent: running it repeatedly produces one entry per eligible ticket, with no duplicates, and reports counts of indexed, skipped, and removed tickets.
- **FR-018**: A rebuild or indexing failure MUST leave the previously working knowledge base searchable and MUST NOT terminate the request without a clear outcome.
- **FR-019**: The system MUST include 18 additional realistic seeded tickets that are resolved or closed, with three per topic across Authentication/SSO, Network/VPN, Hardware, Billing, Email, and Software Access, each carrying a written resolution comment; seeding MUST be safe to run repeatedly.
- **FR-020**: Seeded and newly resolved tickets MUST be discoverable through similarity search once indexed, without further manual setup.

**User experience**

- **FR-021**: The ticket creation form MUST show up to three similar resolved/closed tickets with percentage similarity and resolution snippets before the ticket is submitted, refreshing when the draft's meaningful title or description changes, without blocking or delaying submission.
- **FR-022**: The ticket detail view MUST show up to three similar resolved/closed tickets, excluding the ticket being viewed, and MUST update when a different ticket is opened.
- **FR-023**: A suggestion MUST be navigable when the user is permitted to view the matched ticket; when the user is not permitted, the suggestion MUST explain why it cannot be opened and MUST NOT expose data beyond FR-009.
- **FR-024**: Both employees and agents MUST see suggestions; existing ticket ownership and role permissions MUST remain unchanged everywhere else in the application.
- **FR-025**: The suggestion area MUST show distinct loading, empty, and error states, and an error state MUST offer a way to retry.

**Verification**

- **FR-026**: Automated backend tests MUST cover indexing scope, result fields and ordering, score bounds, exclusion, empty results, query validation, authentication and rebuild authorization, idempotent rebuild and removal, graceful degradation, and the seeded data set, using deterministic embeddings so no network or external service is required.
- **FR-027**: The repository MUST include a repeatable 10-query relevance evaluation that records, for each query, whether the returned matches are relevant, and the run MUST achieve at least 7 of 10 relevant queries.
- **FR-028**: The repository MUST include a local latency measurement for the search path that reports at least the 95th percentile and demonstrates it is below 1.5 seconds for a warm local run.

### Key Entities

- **Knowledge-Base Entry**: A searchable representation of one resolved or closed ticket, containing the ticket identifier, title, description, category, status, resolution text, masked content, a semantic vector, and an index timestamp/content fingerprint.
- **Resolution Text**: The agent-authored closing explanation for a ticket, assembled from its resolution comments with a description fallback; it supplies the snippet shown to users.
- **Search Request**: The free-text query plus an optional ticket identifier to exclude, issued by an authenticated user.
- **Similar Ticket Match**: One search result: ticket identifier, title, category, status, resolution snippet, and similarity score between 0.0 and 1.0.
- **Rebuild Report**: The outcome of a knowledge-base rebuild: number of tickets indexed, skipped, and removed, plus any recoverable failures.
- **Seed Ticket**: One of 18 fixed, realistic resolved/closed support tickets spanning the six required topic areas, each with a resolution comment and stable identifying details.
- **Evaluation Query**: One of 10 fixed queries with the ticket content it should retrieve and a human relevance judgement for the run report.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a warm local machine, 95% of similarity searches return their matches in under 1.5 seconds, measured over a run of 30 sequential search requests.
- **SC-002**: At least 7 of the 10 fixed evaluation queries return results a reviewer judges relevant to the query.
- **SC-003**: 100% of returned matches are resolved or closed tickets, 100% exclude the requested ticket, and 100% carry a similarity score inside 0.0 to 1.0.
- **SC-004**: The seed adds exactly 18 new resolved/closed tickets — three for each of the six required topic areas — and all 18, plus the pre-existing terminal tickets, are retrievable by a search that targets their subject.
- **SC-005**: In the reference draft scenario, the ticket most relevant to the draft appears among the top three suggestions.
- **SC-006**: 0 displayed snippets contain an unmasked email address, an unmasked phone number, a reporter name, or a reporter email.
- **SC-007**: 100% of unauthenticated searches are rejected, 100% of employee rebuild attempts are denied, and 100% of agent rebuild attempts are accepted.
- **SC-008**: A simulated embedding outage produces a readable, non-blocking notice in both suggestion locations, and ticket creation/viewing still succeeds in 100% of attempts.
- **SC-009**: After an application restart, previously indexed tickets remain searchable and no full re-embedding of unchanged tickets is required.
- **SC-010**: The complete automated test suite, including all pre-existing tests (with the existing seed-count assertions updated for the 18 new seeded tickets), passes with zero failures and requires no live embedding service.
- **SC-011**: In 100% of suggestion states that contain at least one match, the resolution snippet and percentage are readable in the form without navigating away from the draft.

## Assumptions

- **Interface contract**: The search operation is exposed as authenticated `POST /kb/similar` (query text plus optional `exclude_ticket_id`) and the rebuild operation as agent-only `POST /kb/reindex`, consistent with the requested API surface and the application's existing Problem Details error style.
- **Embedding provider and storage**: The persistent local vector store is ChromaDB and embeddings come from Gemini's `gemini-embedding-001` model. Provider credentials stay in `.env`; the index directory is local and not committed.
- **Test isolation**: Automated tests and the relevance/latency tooling must not touch the real local database, the real index, or the external embedding service; deterministic fake embeddings stand in for Gemini.
- **Topic areas versus categories**: The six required topic areas (Authentication/SSO, Network/VPN, Hardware, Billing, Email, Software Access) describe the content of the seeded tickets. They are expressed through the existing category values (`general`, `it`, `access`, `billing`, `hr`, `facilities`) rather than extending the category taxonomy.
- **Resolution text source**: The application has no dedicated resolution field, so resolution text is assembled from comments written on resolved/closed tickets, preferring the most recent agent-authored comment(s) and treating a populated suggested reply as supporting text. If none exist, the description is used and the snippet says no resolution was recorded.
- **Refresh mechanism**: Index refresh happens as tickets change and on explicit agent rebuild; there is no separate background scheduler in scope. Searches always read the latest successfully indexed state.
- **Navigation model**: The frontend has no URL router today. "Clickable navigation" means selecting the matched ticket in the existing workspace view, subject to the caller's current permissions. Cross-requester matches are shown as read-only knowledge for employees and are fully navigable for agents.
- **Similarity semantics**: Scores are cosine similarities mapped into 0.0–1.0 (negative values clamped to 0). No minimum relevance threshold is enforced; weak matches are shown with low percentages and ordered last.
- **Triggering in the form**: Suggestions are requested once the draft has a meaningful title and description and are refreshed when that content materially changes; the implementation may debounce or expose an explicit check action. Suggestions never gate submission.
- **Rebuild cost**: Rebuild is a synchronous, locally scoped operation suitable for the current data volume; the 1.5-second target applies to the search path, not to a full rebuild.
- **Evaluation nature**: The 10-query relevance evaluation is a human-judged, repeatable script rather than an automated CI gate; its result is recorded in the feature's verification notes.
- **Backward compatibility**: Ticket creation, listing, detail, comments, SLA, AI triage, and assistant behavior are unchanged; the new panel is additive and its failure never breaks the surrounding screen.
- **Data volume**: The knowledge base is expected to hold at most a few thousand tickets for this release; sizing beyond that is out of scope.
