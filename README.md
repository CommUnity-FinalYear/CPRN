# CommUnity Backend

This is the FastAPI backend for the CommUnity platform.

## Setup Instructions

### 1. Docker Prerequisites
Ensure you have Docker and Docker Compose installed on your machine.

### 2. Environment Configuration
1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Open `.env` and configure your local settings.

### 3. Google OAuth Configuration
To enable Google Sign-In, you need to create OAuth 2.0 credentials in the Google Cloud Console.
1. Go to Google Cloud Console.
2. Create a new project.
3. Configure the OAuth Consent Screen.
4. Create Credentials -> OAuth client ID (Web application).
5. Add `http://localhost:3000` to Authorized JavaScript origins.
6. Add `http://localhost:8000/api/auth/google/callback` (or your frontend callback URL) to Authorized redirect URIs.
7. Copy the **Client ID** and **Client Secret** into your `.env` file under `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

### 4. Running the Application
The easiest way to run the database and the API is via Docker Compose.
```bash
docker-compose up -d --build
```
This will start:
- PostgreSQL on port `5444`
- FastAPI on port `8000`

The API container will automatically run the Alembic database migrations on startup.

### 5. Local Development (Without Docker for API)
If you prefer running FastAPI locally without Docker (while keeping Postgres in Docker):
1. Start Postgres: `docker-compose up -d db`
2. Install dependencies: `pip install -r requirements.txt`
3. Run migrations: `alembic upgrade head`
4. Run FastAPI: `uvicorn app.main:app --reload`

### 6. API Documentation
Once the API is running, the interactive Swagger documentation is available at:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### 7. Authentication Flow
- **Email/Password**: Use `/api/auth/register` to create an account, and `/api/auth/login` to get a JWT token.
- **Google Sign-In**: The frontend obtains the Google Identity Token, and sends it to `/api/auth/google`. The backend validates the token, links it to an existing account if necessary, and returns a session JWT.

### 8. API Endpoint List
- `GET /health` - Health check
- `POST /api/auth/register` - Local registration
- `POST /api/auth/login` - Local login
- `POST /api/auth/google` - Google OAuth login
- `GET /api/auth/me` - Get current user profile
- `GET /api/problems` - List problems
- `POST /api/problems` - Create a problem
- `GET /api/problems/{id}` - Get a problem
- `PUT /api/problems/{id}` - Update a problem
- `DELETE /api/problems/{id}` - Delete a problem
- `GET /api/messages/threads` - Get user's message threads
- `GET /api/messages/threads/{id}` - Get a specific thread
- `POST /api/messages/proposals` - Submit a proposal for a problem
- `POST /api/messages/threads/{id}/messages` - Send a message in a thread
- `POST /api/upload` - Upload an image or document
