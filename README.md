# Test WebSite — Phase 1

Vue 3 + FastAPI + PostgreSQL user registration/login starter. Judge0 and examination functions are **not implemented yet**.

## Prerequisites
- Python 3.11+
- Node.js 20+
- Docker + Docker Compose

## Start
```bash
cp .env.example .env
# Edit .env: set SECRET_KEY to a strong random value
# Generate example: python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up -d db redis
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

In another terminal:
```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and API docs at http://localhost:8000/docs.

## Create an admin (run inside backend with virtual environment activated)
```bash
python scripts/create_admin.py
```

## API endpoints
- `GET /health`
- `POST /api/auth/register` (username, email, password)
- `POST /api/auth/login` (username, password)
- `GET /api/users/me` (Bearer token)
- `GET /api/admin/overview` (admin only)

## Notes
- `Base.metadata.create_all()` is for local development only. Introduce Alembic migrations before production.
- The database password and open ports in docker-compose are for local development only.
- Access token is held in sessionStorage for this MVP; for production consider secure HttpOnly cookies, CSRF defenses and refresh-token strategy.
- Add rate limiting, account recovery, HTTPS, audit logs, and test coverage before public deployment.
- Redis is started for future Celery integration but is not used in Phase 1.
