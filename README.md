# CommUnity (CPRN)

A collaborative platform for community problem resolution through expert validation and team-based innovation.
Community members post problems, student teams submit structured proposals, and domain experts review them, while a
rule-based abuse detector holds suspicious submissions for administrator review.

Paper: *A Collaborative Platform for Community Problem Resolution Through Expert Validation and Team-Based Innovation*,
AVARTA 2026, paper ID PID524.

## Repository layout

| Folder | What it is |
|---|---|
| `cprn-backend/` | FastAPI + PostgreSQL 15 API: roles, teams, proposals, expert review, moderation, ranked search, abuse detector, tests |
| `cprn-frontend/` | Next.js web app |
| `experiments/` | Reproducible evaluation for the paper: retrieval, abuse detection, latency, figures and the manuscript build scripts |

The backend and frontend keep their full commit history (merged here with `git subtree`).

## Getting started

- Backend: copy `cprn-backend/.env.example` to `cprn-backend/.env` and fill in your own values, then see `cprn-backend/docker-compose.yml`.
- Frontend: copy `cprn-frontend/.env.example` to `cprn-frontend/.env.local`, then `npm install` and `npm run dev` in `cprn-frontend/`.
- Experiments: see `experiments/README.md`.

Never commit a real `.env` file.
