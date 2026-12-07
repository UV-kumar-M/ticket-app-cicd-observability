# Specification — Support Ticket Frontend

## 1. Overview
Single-page React + TypeScript application consuming the Day 10 `ticket-api-persistence` FastAPI service (`http://127.0.0.1:8000`).

## 2. Backend Contract Alignment
- **Pagination Envelope:** `GET /tickets`, `GET /users`, `GET /tickets/{id}/comments` return `{ items, total, limit, offset }`.
- **Enums:**
  - `TicketStatus`: `"open" | "in_progress" | "resolved" | "closed"`
  - `TicketPriority`: `"low" | "medium" | "high" | "critical"`
  - `UserRole`: `"requester" | "agent"`
- **Error Format (`application/problem+json`):**
  - `404` / `409`: `{ type, title, status, detail, instance }`
  - `422`: adds `errors: Array<{ field: string; message: string; type: string }>`

## 3. Functional Requirements
### Layout: Master-Detail Workspace
- Desktop (`>= 960px`) uses a 2-column master-detail split-pane: the ticket list and filters on the left, and the selected ticket detail on the right.
- The sticky header remains fixed, while the left and right panes scroll independently; the filter bar and pagination stay pinned.
- Below `960px`, the columns stack in normal document flow.
- On initial load, the first loaded ticket is selected automatically unless the user explicitly closes the detail pane.

### Screen 1: Ticket List & Filters
- Fetch `GET /tickets` with `status`, `priority`, `limit=10`, `offset`.
- Client-side keyword search filters ticket ID, `title`, and `description` on the loaded page. A leading `#` is ignored, so `11` and `#11` both match ticket 11.
- Pagination controls (`Previous` / `Next`) with `Showing X–Y of Z`.
- Distinct **Loading**, **Empty**, and **Error** (with Retry button) states.

### Screen 2: Create Ticket Modal
- The header exposes a `+ New Ticket` button that opens the create-ticket modal.
- Controlled fields: `title` (required, 3–120 chars), `description` (required, 1–2000 chars), `priority` (default `medium`), `reporter_id` (select from `GET /users`).
- Client-side validation on submit/blur before network call + server `422` field error mapping.
- On `201 Created`: close the modal, refresh the ticket list, and select the created ticket.

### Screen 3: Ticket Detail, Status Update & Comments
- Selecting a ticket fetches `GET /tickets/{ticket_id}` (`TicketDetailResponse` with `reporter` and ordered `comments`).
- **Status Change:** Dropdown/buttons calling `PATCH /tickets/{ticket_id}` with `{ status }`, updating UI immediately with optimistic/refetch feedback and error rollback.
- **Delete Ticket:** Button with confirmation step calling `DELETE /tickets/{ticket_id}` (`204 No Content`), returning to list.
- **Comments:** `CommentList` showing author name (resolved from `users` map) + timestamp + body, and `CommentForm` (`author_id` select, `body` 1–1000 chars) calling `POST /tickets/{ticket_id}/comments`.

## 4. Acceptance Criteria
- `npm run lint` and `npm run build` pass with 0 errors.
- All 3 screens verified end-to-end against live FastAPI + SQLite persistence.
- Lighthouse Accessibility score >= 90.