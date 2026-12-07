# Support Desk Frontend

A React + TypeScript single-page application for viewing, creating, updating, and commenting on support tickets against the Day 10 `ticket-api-persistence` FastAPI backend.

## Overview & Tech Stack

- **React 19** with functional components and hooks
- **TypeScript** (strict mode) for typed API contracts and UI state
- **Vite** for local development and production builds
- **ESLint** for linting
- Native `fetch` API client with `AbortSignal` support and RFC 9457 `application/problem+json` error handling

## Folder Structure

The project follows the structure enforced by [`AGENTS.md`](./AGENTS.md):

```text
src/
├── api/                  # Typed fetch client and endpoint wrappers
│   ├── client.ts
│   ├── ticketsApi.ts
│   └── usersApi.ts
├── components/
│   ├── common/           # Reusable, domain-agnostic UI primitives
│   │   ├── AppHeader.tsx
│   │   ├── EmptyState.tsx
│   │   ├── ErrorBanner.tsx
│   │   ├── LoadingState.tsx
│   │   ├── PriorityBadge.tsx
│   │   └── StatusBadge.tsx
│   └── tickets/          # Ticket feature components
│       ├── CommentForm.tsx
│       ├── CommentList.tsx
│       ├── CreateTicketForm.tsx
│       ├── TicketCard.tsx
│       ├── TicketDetailView.tsx
│       ├── TicketFilterBar.tsx
│       └── TicketList.tsx
├── hooks/                # Async state, loading/error handling, cleanup
│   ├── requestError.ts
│   ├── useTicketDetail.ts
│   ├── useTickets.ts
│   └── useUsers.ts
├── types/                # Backend-aligned TypeScript interfaces/unions
│   └── api.ts
├── App.css               # App layout and component styling
├── App.tsx               # Top-level layout and view coordination
├── index.css             # Global tokens/reset
└── main.tsx              # App entry point
```

## Prerequisites

- **Node.js 20+** (recommended) and npm
- **Day 10 `ticket-api-persistence` backend** running locally
- Backend CORS configured to allow requests from `http://localhost:5173`

The frontend reads the API base URL from `VITE_API_BASE_URL`.

## Setup & Commands

1. **Create your environment file**

   ```bash
   cp .env.example .env
   ```

   Default `.env.example` value:

   ```env
   VITE_API_BASE_URL=http://127.0.0.1:8000
   ```

2. **Install dependencies**

   ```bash
   npm install
   ```

3. **Start the development server**

   ```bash
   npm run dev
   ```

   Vite serves the app at `http://localhost:5173` by default.

4. **Run lint checks**

   ```bash
   npm run lint
   ```

5. **Build for production**

   ```bash
   npm run build
   ```

## Lighthouse Results

| Category        | Score |
|-----------------|------:|
| Performance     | 100   |
| Accessibility   | 100   |
| Best Practices  | 100   |
| SEO             | 91    |

## Known Limitations / Future Improvements

- **Mobile master-detail behavior:** Below `960px`, the layout stacks into a single-column document flow. A future improvement is dedicated mobile view switching between list and detail.
- **Client-side search scope:** Search currently matches ticket ID, title, and description on the loaded page only.
- **Pagination UX:** Page navigation is offset-based; adding page numbers, page size controls, or URL-synced filters would improve deep linking.
- **Test coverage:** Add component/integration tests for critical flows (create, status update, delete, comments, error states).
- **SEO polish:** Improve SEO score with richer metadata, canonical/social tags, and deployment-specific indexing configuration where appropriate.
