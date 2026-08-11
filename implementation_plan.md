# CommUnity Backend Implementation Plan

This document outlines the strategy for building the production-ready FastAPI backend for CommUnity, aligning with the existing Next.js frontend requirements.

## User Review Required

Please review the proposed backend structure, the models, and API endpoints below. 

> [!IMPORTANT]
> **Google OAuth Configuration:** To implement Google Sign-In properly, I will need you to set up a Google Cloud Project with an OAuth 2.0 Client ID and provide the `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` via environment variables or a `.env` file once I provide the `.env.example`.

## Proposed Changes

We will refactor the existing `app/` directory to create a modular structure, add Alembic for database migrations, and implement the necessary services and endpoints.

### 1. Database & Migrations
- Set up **Alembic** for managing database migrations (currently missing).
- Define the data models using SQLAlchemy 2.0 (async):
  - `User`: Handles both email/password and Google OAuth accounts.
  - `Problem`: Stores problem details and links to the author (`User`).
  - `ProblemStats`: Stores likes, comments, and views.
  - `MessageThread`: Represents a proposal/conversation thread between an applicant and an author.
  - `Message`: Contains individual messages within a thread.

### 2. Core & Configuration
- Create `app/core/config.py` using `pydantic-settings` to handle environment variables (`DATABASE_URL`, `SECRET_KEY`, `GOOGLE_CLIENT_ID`, etc.).
- Create `app/core/security.py` for password hashing (Argon2/bcrypt) and JWT generation/verification.
- Create `app/core/oauth.py` to handle the Google OpenID Connect flow.

### 3. Schemas (Pydantic Models)
- Create `app/schemas/` directory with Pydantic models for request validation and response formatting (`user.py`, `auth.py`, `problem.py`, `message.py`, `upload.py`).
- Implement strict validation for email format, project types, poster types, and file uploads.

### 4. Services (Business Logic)
- Create `app/services/` to encapsulate business logic:
  - `auth_service.py`: Registration, login, JWT management, and user duplication checks.
  - `oauth_service.py`: Google token verification and OAuth flow handling.
  - `problem_service.py`: Problem creation, fetching, and authorization checks.
  - `message_service.py`: Proposal creation, thread management, and message sending.
  - `storage_service.py`: Abstract file storage service, starting with local file storage.

### 5. API Routers
- Create `app/api/routers/` to define the modular endpoints:
  - `auth.py`: `/api/auth/register`, `/api/auth/login`, Google login endpoints.
  - `users.py`: Endpoints for managing user profiles (if needed).
  - `problems.py`: `/api/problems`, `/api/problems/{id}` with filtering and sorting.
  - `messages.py`: `/api/messages/threads`, `/api/messages/proposals`, etc.
  - `uploads.py`: `/api/upload` handling `multipart/form-data`.
- Update `app/main.py` to include these routers, configure CORS, and retain health-check endpoints.

### 6. Dependencies
- Create `app/dependencies/auth.py` to provide `get_current_user` and `get_current_active_user` FastAPI dependencies for route protection.

### 7. Docker & Environment
- Keep and enhance the current `docker-compose.yml` to ensure FastAPI waits for PostgreSQL.
- Update `Dockerfile` to install any new dependencies (e.g., `passlib`, `argon2-cffi`, `python-jose`, `httpx` for Google Auth, `alembic`).
- Provide `.env.example` with all required environment variables.

### 8. Testing
- Implement basic unit/integration tests using `pytest` and `httpx` for standard API flows.

## Verification Plan

### Automated Tests
- I will create a test suite with `pytest` covering:
  - User Registration and Login flows.
  - Protected endpoint access.
  - Problem creation and retrieval.
  - Message thread authorization.
  - File upload restrictions.

### Manual Verification
- Run Docker Compose and verify that the backend and database start successfully.
- Apply Alembic migrations and verify the table schemas.
- Use the `/docs` (Swagger UI) to test each endpoint manually, ensuring proper validation and response shapes.
- I will ask you to verify the Google OAuth integration using your valid credentials.
