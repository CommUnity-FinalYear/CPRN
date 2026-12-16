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

## Run it locally

### What you need

- Git
- Docker Desktop (runs PostgreSQL 15 and the API)
- Node.js 20 or newer (runs the web app)

### 1. Clone

```bash
git clone https://github.com/CommUnity-FinalYear/CPRN.git
cd CPRN
```

### 2. Configure the backend

```bash
cd cprn-backend
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
```

Open `cprn-backend/.env` and set at least:

| Setting | What to put |
|---|---|
| `POSTGRES_PASSWORD` | any password; use the same one inside `DATABASE_URL` |
| `SECRET_KEY` | a long random value: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |

Optional: `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` for Google sign-in, and `RESEND_API_KEY` for verification and
password-reset e-mails. Without them, e-mail and password sign-up still works, but no e-mails are sent.

### 3. Start the database and the API

```bash
docker compose up --build -d
```

This starts PostgreSQL on `127.0.0.1:5444`, applies all database migrations and serves the API at
<http://localhost:8000> (interactive docs at <http://localhost:8000/docs>). Check it with `docker compose ps` and
`docker compose logs -f api`.

The containers are named `cprn_postgres` and `cprn_fastapi` and use host ports 5444 and 8000. If another project
already uses those names or ports, change them in `cprn-backend/docker-compose.yml`.

### 4. Start the web app

In a second terminal:

```bash
cd cprn-frontend
cp .env.example .env.local      # Windows PowerShell: Copy-Item .env.example .env.local
npm install
npm run dev
```

Open <http://localhost:3000>. `NEXT_PUBLIC_API_URL` in `.env.local` must point to the API (default
`http://localhost:8000`). Set `NEXT_PUBLIC_GOOGLE_CLIENT_ID` only if you use Google sign-in.

### 5. Create the first administrator and experts

Register an account in the web app, then give it a role from the command line (roles cannot be chosen at sign-up):

```bash
docker exec cprn_fastapi python -m app.cli set-role --email you@example.com --role admin
docker exec cprn_fastapi python -m app.cli set-role --email expert@example.com --role expert
docker exec cprn_fastapi python -m app.cli list-staff
```

After that, the administrator can manage roles from the admin page.

### Optional: demo data

Adds example users and problems (local development only; never deletes anything):

```bash
docker exec -e SEED_DEMO_PASSWORD=choose-a-password cprn_fastapi python seed.py
```

### Stop

```bash
cd cprn-backend
docker compose stop             # keeps the data; `docker compose start` resumes
```

## Run the tests

The backend tests need their own throw-away PostgreSQL database; see the instructions at the top of
`cprn-backend/tests/conftest.py`. The evaluation behind the paper is described in `experiments/README.md`.

Never commit a real `.env` file.
