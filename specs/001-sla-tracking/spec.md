# Feature Specification: SLA Tracking for Support Tickets

**Feature Branch**: `[001-sla-tracking]`  
**Created**: 2026-12-07  
**Status**: Draft  
**Input**: User description: "Add end-to-end SLA tracking to the Support Ticket App: 1. On ticket creation, calculate sla_due_at (UTC) from priority using business hours (excluding Saturdays and Sundays): critical = 4h, high = 8h, medium = 24h, low = 72h. 2. Expose is_overdue (boolean: true when ticket status is not resolved or closed and current UTC time > sla_due_at) on TicketResponse and TicketDetailResponse. 3. Add GET /tickets/sla-summary returning counts (total, overdue, due_soon within 4 hours and not overdue/resolved/closed, on_track), scoped by user role (employee sees own tickets; agent sees all). 4. Display each ticket's sla_due_at, an overdue/on-track badge, and a dashboard SLA summary bar in the React frontend (including JWT Bearer auth wiring between frontend and backend)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See SLA Due Date and Overdue Status on Tickets (Priority: P1)

As a support user (employee or agent), when I view a ticket in a list or in its detail view, I can
see when the ticket is due and whether it is overdue so I can prioritize my work.

**Why this priority**: This is the core value of the feature—without a visible due date and overdue
indicator, users cannot act on SLA commitments. It also establishes the underlying due-date and
overdue rules that all other stories depend on.

**Independent Test**: Can be fully tested by creating tickets of different priorities and confirming
each shows the correct due date and an accurate overdue, due-soon, or on-track badge in both list and
detail views.

**Acceptance Scenarios**:

1. **Given** an employee creates a ticket with priority "critical", **When** the ticket is saved,
   **Then** the ticket's SLA due date is set to 4 business hours after creation time (UTC),
   excluding Saturdays and Sundays.
2. **Given** an employee creates a ticket with priority "high", "medium", or "low", **When** the
   ticket is saved, **Then** the SLA due date is set to 8, 24, or 72 business hours after creation
   time (UTC) respectively, excluding Saturdays and Sundays.
3. **Given** an open ticket whose due date is in the past, **When** a user views the ticket in a
   list or detail view, **Then** the ticket is marked as overdue.
4. **Given** an open ticket whose due date is in the future, **When** a user views the ticket,
   **Then** the ticket is marked as on track (not overdue).
5. **Given** a ticket with status "resolved" or "closed" whose due date is in the past, **When** a
   user views the ticket, **Then** the ticket is NOT marked as overdue.
6. **Given** a ticket is displayed, **When** the user views it, **Then** the SLA due date is shown
   in a clear, readable format alongside an overdue, due-soon, or on-track badge.

---

### User Story 2 - View an SLA Summary Dashboard (Priority: P2)

As a support user, I can see a summary of ticket SLA health (total, overdue, due soon, on track) so
I can quickly understand workload risk without scanning every ticket.

**Why this priority**: The summary gives immediate situational awareness and complements the per-ticket
indicators, but it depends on the SLA calculations from Story 1.

**Independent Test**: Can be fully tested by creating a mix of tickets in known SLA states and
confirming the summary counts match the expected totals for the signed-in user's role.

**Acceptance Scenarios**:

1. **Given** tickets exist in various SLA states, **When** an agent views the SLA summary, **Then**
   the summary shows counts for total, overdue, due soon (within 4 hours, not overdue, and not
   resolved/closed), and on track across all tickets.
2. **Given** tickets exist owned by different employees, **When** an employee views the SLA summary,
   **Then** the summary includes only that employee's own tickets.
3. **Given** an agent views the SLA summary, **When** the summary is displayed, **Then** it includes
   tickets from all employees.
4. **Given** the SLA summary is displayed on the dashboard, **When** the user views the dashboard,
   **Then** the four counts (total, overdue, due soon, on track) are visible in a summary bar.

---

### User Story 3 - Authenticated Access to SLA Information (Priority: P3)

As a support user, I must be signed in to view tickets and SLA information, and I only see the
tickets I am permitted to see, so that SLA data is protected and role-appropriate.

**Why this priority**: Access control is mandatory for correctness and safety, but it builds on the
project's existing authentication and role rules; it is called out explicitly to ensure the SLA
views are not exposed without proper sign-in and role scoping.

**Independent Test**: Can be fully tested by attempting to view ticket/SLA information while signed
out (access denied) and by confirming an employee cannot see another employee's ticket SLA data.

**Acceptance Scenarios**:

1. **Given** a user is not signed in, **When** they attempt to view tickets or the SLA summary,
   **Then** access is denied and they are prompted to sign in.
2. **Given** an employee is signed in, **When** they view ticket lists, ticket details, or the SLA
   summary, **Then** they see only their own tickets' SLA information.
3. **Given** an agent is signed in, **When** they view ticket lists, ticket details, or the SLA
   summary, **Then** they see SLA information for all tickets.

---

### Edge Cases

- What happens when a ticket is created exactly at a weekend boundary (Saturday or Sunday, UTC)?
  The business-hours calculation skips Saturday and Sunday entirely; the due-date clock advances only
  during business-time on weekdays.
- What happens when a ticket is created on a Friday and the remaining business hours roll past the
  end of the weekday? The remaining hours continue on the next weekday (Monday), skipping the
  weekend.
- What happens when a ticket's status changes to "resolved" or "closed" after its due date? It is no
  longer considered overdue.
- What happens when a ticket is due within 4 hours but is already overdue? It is counted as overdue,
  not as "due soon".
- What happens when a ticket is due within 4 hours but is resolved or closed? It is not counted as
  "due soon" (and not as overdue).
- What badge does a ticket due within 4 hours show? It is not overdue, so it shows the due-soon
  badge; the SLA summary counts it in the `due_soon` bucket.
- What happens when there are no tickets in scope? The SLA summary shows zero for all counts.
- What happens when the due date is exactly equal to the current time? The ticket is treated as
  overdue only when current time is strictly greater than the due date (the "due_soon"/on-track
  boundary at the exact moment follows the same strict comparison).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST calculate an SLA due date at the moment a ticket is created, based on the
  ticket's priority.
- **FR-002**: System MUST use the following priority-to-business-hours mapping: critical = 4 business
  hours, high = 8 business hours, medium = 24 business hours, low = 72 business hours.
- **FR-003**: System MUST calculate business hours in UTC and MUST exclude Saturdays and Sundays
  from the business-hours count.
- **FR-004**: System MUST store the calculated SLA due date on the ticket and make it available
  wherever ticket information is shown (list and detail views).
- **FR-005**: System MUST determine a ticket to be overdue when the ticket's status is neither
  "resolved" nor "closed" and the current UTC time is strictly later than the ticket's SLA due date.
- **FR-006**: System MUST expose the SLA classification (overdue, due soon, or on track) for every
  ticket shown in list and detail views.
- **FR-007**: System MUST provide an SLA summary that reports counts for: total tickets in scope,
  overdue tickets, due-soon tickets, and on-track tickets.
- **FR-008**: System MUST define "due soon" as: not overdue, not resolved, not closed, and SLA due
  date within the next 4 hours from the current UTC time.
- **FR-009**: System MUST define "on track" as tickets in scope that are not overdue and not
  due soon (including resolved/closed tickets that are not overdue by definition).
- **FR-010**: System MUST scope the SLA summary by user role: an employee sees counts for only their
  own tickets; an agent sees counts for all tickets.
- **FR-011**: System MUST scope ticket list/detail SLA information by the same role and ownership
  rules (employees see only their own tickets; agents see all).
- **FR-012**: System MUST require users to be signed in before viewing tickets or SLA information.
- **FR-013**: The dashboard MUST display an SLA summary bar showing total, overdue, due soon, and
  on-track counts for the signed-in user’s scope.
- **FR-014**: Each ticket shown in the interface MUST display its SLA due date and a visible badge
  indicating one of: overdue, due soon, or on track. The badge classification MUST use the same rules
  as the SLA summary.
- **FR-015**: SLA due date and SLA classification MUST remain consistent between the per-ticket
  display and the SLA summary for the same point-in-time view: each ticket's badge (overdue, due soon,
  or on track) MUST match the summary bucket in which that ticket is counted.

### Key Entities *(include if feature involves data)*

- **Ticket (existing, extended)**: A support request with an owner (employee), priority, status, and
  creation time. Extended with an SLA due date and a derived SLA classification (overdue, due soon,
  or on track).
- **SLA Summary**: A point-in-time aggregate of tickets in the current user's scope, containing
  counts for total, overdue, due soon, and on track. It is derived from ticket data, not stored as
  a separate record.
- **User (existing)**: An authenticated person with a role of employee or agent; role determines
  which tickets are in scope.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of newly created tickets receive an SLA due date that matches the priority
  mapping (4/8/24/72 business hours) and excludes Saturdays and Sundays.
- **SC-002**: Users can identify whether a ticket is overdue, due soon, or on track within 2 seconds
  of viewing a ticket list or ticket detail. Measured by the Playwright E2E flow: elapsed time from
  view render to the SLA badge being visible and asserted is less than 2 seconds on the reference
  local environment.
- **SC-003**: The SLA summary counts (total, overdue, due soon, on track) exactly match the
  per-ticket badge classifications for the same user scope in 100% of test cases, and
  `total == overdue + due_soon + on_track`.
- **SC-004**: 100% of attempts to view ticket or SLA information while signed out are denied.
- **SC-005**: 100% of employee-scoped views show only that employee's tickets; 100% of agent-scoped
  views include all tickets.
- **SC-006**: Users can determine overall SLA health from the dashboard summary bar without opening
  individual tickets.

## Assumptions

- "Business hours" for SLA calculation means elapsed clock hours counted only on weekdays
  (Monday–Friday, UTC). There are no daily working-hour windows (e.g., 9–5) unless specified later;
  a full weekday counts as 24 business hours. This matches the simplest interpretation of "excluding
  Saturdays and Sundays" with hour-based targets.
- The SLA due date is calculated once at ticket creation and does not change when priority or status
  changes (no recalculation on update) unless a future feature specifies otherwise.
- "On track" in the summary includes all non-overdue, non-due-soon tickets in scope, including
  resolved/closed tickets, so that total = overdue + due_soon + on_track.
- The existing Support Ticket App already has the concepts of users, roles (employee/agent),
  tickets, ticket ownership, and ticket statuses including resolved and closed.
- Signed-in access and role/ownership enforcement follow the project's existing access-control rules;
  this feature extends those rules to the SLA summary and SLA fields.
- The "due soon" window is 4 hours, as stated in the feature description.
- SLA due dates are displayed to users in a human-readable local/standard format; the underlying
  reference time for calculations is UTC.
