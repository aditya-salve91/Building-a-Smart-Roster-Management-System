# DataStraw - Smart Roster Management System

A production-style, database-backed workforce and monthly roster platform built with FastAPI and Angular 18.

## Features

- JWT authentication and role-based access control
- Dashboard metrics from live backend APIs
- 30-seed employees, 25 brands, 4 pods, and dynamic processes
- Employee, pod, brand, process, assignment, leave, holiday, and conflict APIs
- Deterministic monthly roster generation
- Approved leave, weekly-off, holiday, workload, and staffing checks
- Draft, validation, publishing, and conflict resolution workflows
- Seeded challenging scenario: Brand A / Rahul / Customer Support plus backup coverage
- Swagger/OpenAPI documentation

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Admin | `admin@datastraw.com` | `admin` |
| Operations Manager | `manager@datastraw.com` | `manager` |
| Pod Lead | `podlead@datastraw.com` | `lead` |
| Employee | `employee@datastraw.com` | `employee` |

## Project structure

```text
backend/
  app/
    models/
    routers/
    services/
    schemas.py
    security.py
  alembic/
  tests/
frontend/
  src/app/
    core/
    features/
```

## Backend setup

Python 3.11+ is required. The local default uses SQLite for a zero-setup demo; set PostgreSQL in production.

```powershell
cd C:\Users\Admin\OneDrive\Building-a-Smart-Roster-Management-System
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

Backend: `http://127.0.0.1:8000`

Swagger: `http://127.0.0.1:8000/docs`

## Frontend setup

```powershell
cd C:\Users\Admin\OneDrive\Building-a-Smart-Roster-Management-System\frontend
npm install
npm start
```

Frontend: `http://localhost:4200`

## Tests

```powershell
cd C:\Users\Admin\OneDrive\Building-a-Smart-Roster-Management-System\backend
..\.venv\Scripts\python.exe -m pytest tests -q
```

## Database migrations

The application creates and seeds its schema automatically for local development. For managed deployments, configure `DATABASE_URL` to PostgreSQL and run:

```powershell
alembic upgrade head
```

PostgreSQL example:

```text
postgresql+psycopg://USER:PASSWORD@HOST:5432/datastraw
```

## Deployment

### Backend

Deploy `backend/` to Render, Railway, Azure App Service, or another Python host. Set:

- `DATABASE_URL`
- `JWT_SECRET`
- `JWT_ALGORITHM=HS256`
- `ACCESS_TOKEN_EXPIRE_MINUTES`
- `CORS_ORIGINS=https://your-angular-domain`
- `ENVIRONMENT=production`

Start command:

```text
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Provision a managed PostgreSQL database and run migrations before starting traffic. Use HTTPS and a strong random JWT secret.

### Frontend

Update `baseUrl` in `frontend/src/app/core/api.service.ts` to the deployed backend URL, then build and deploy `frontend/dist/frontend` to Azure Static Web Apps, Netlify, Vercel, or a static web server:

```powershell
npm run build
```

## Assessment approach

1. **Relationships:** Employees belong to pods and have many-to-many assignments to brands and processes. Normalised assignment rows carry dates, priority, allocation, and active state.
2. **Roster generation:** The engine opens each operating process day, filters eligible assigned employees, and prioritises lowest workload while enforcing leave, weekly offs, public holidays, assignment dates, and maximum working days.
3. **Single vs. multi-resource brands:** The same assignment table supports both. Minimum staffing comes from the process, so one or multiple eligible employees can satisfy coverage.
4. **Dedicated employee unavailable:** Eligible backup assignments are evaluated; if no backup exists, the engine produces a feasible partial roster and visible staffing conflict.
5. **Conflicts:** Mandatory gaps remain unresolved and critical; preference violations are distinguishable by status and severity. Publishing is blocked for unresolved critical conflicts.
6. **Automation vs. human control:** Deterministic allocation and revalidation are automated. Publishing, leave approval, manual edits, and replacement approval remain human-controlled.
7. **Scaling:** Add database indexes, cache/read replicas, pagination, background roster jobs, and process-by-process workload partitioning; current deterministic allocation is bounded and auditable.
8. **Next week improvements:** Full Angular CRUD screens for every module, approval-request UI, calendar matrix views, async job processing, Redis caching, and end-to-end Playwright tests.

## Known limitations

- The local SQLite database is for development and assessment demonstration; production PostgreSQL is the target.
- Core roster APIs are complete, while some Angular CRUD modules are represented through navigation/API-ready surfaces rather than every modal form.
- Publishing requires no unresolved critical conflict; warning-level preference conflicts can be resolved separately.
