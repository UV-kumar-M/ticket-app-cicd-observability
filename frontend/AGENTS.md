# Engineering Rules — Ticket Frontend

## Tech Stack & Tooling
- React 19 + TypeScript (strict mode) + Vite.
- Linting: ESLint (`npm run lint`); Type-check & bundle: `npm run build`.
- Environment config: Read `VITE_API_BASE_URL` via `import.meta.env` (never hardcode URLs; maintain `.env.example`).

## Mandatory Folder Structure
- `src/types/` — Pure TypeScript interfaces/unions matching backend schemas (`api.ts`).
- `src/api/` — Typed `fetch` client, `AbortSignal` support, and RFC 9457 `application/problem+json` error parser (`client.ts`, `ticketsApi.ts`, `usersApi.ts`).
- `src/hooks/` — Custom hooks encapsulating async state, loading/error handling, and `AbortController` cleanup (`useTickets.ts`, `useTicketDetail.ts`, `useUsers.ts`).
- `src/components/common/` — Reusable, domain-agnostic UI primitives (`StatusBadge.tsx`, `PriorityBadge.tsx`, `LoadingState.tsx`, `EmptyState.tsx`, `ErrorBanner.tsx`).
- `src/components/tickets/` — Feature components (`TicketFilterBar.tsx`, `TicketCard.tsx`, `TicketList.tsx`, `CreateTicketForm.tsx`, `TicketDetailView.tsx`, `CommentList.tsx`, `CommentForm.tsx`).
- `src/App.tsx` — Top-level layout and view coordination only (<= 120 lines; zero raw `fetch` calls).

## Code Quality & Accessibility Standards
- Zero direct DOM manipulation (`document.getElementById`, `querySelector`).
- Always use stable `key={item.id}` on lists; never array indices.
- Semantic HTML landmarks (`<header>`, `<main>`, `<section>`, `<article>`), one `<h1>`, no skipped heading levels (`h1 -> h2 -> h3`).
- Every input/select/textarea must have an explicit `<label htmlFor>`.
- Interactive controls must use native `<button>`/`<a>` with visible `:focus-visible` outlines, descriptive `aria-label`s where needed, and WCAG AA contrast (>= 4.5:1).
- Use `aria-live="polite"` on dynamic status/error/count regions.
- Target **Lighthouse Accessibility >= 90**.