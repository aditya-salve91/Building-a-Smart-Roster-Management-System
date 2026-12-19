# DataStraw - Smart Roster Management System

A production-style, database-backed workforce and monthly roster platform built with FastAPI and Angular 18.

## Features

- JWT authentication and role-based access control
- HeroUI-inspired Angular theme with shared rounded surfaces, accessible controls, and responsive navigation
- Dashboard metrics from live backend APIs
- Signal-managed ECharts workforce analytics with month, pod, brand, process, employee, and conflict filters; live data refreshes every 30 seconds and can be refreshed manually
- 30-seed employees, 25 brands, 4 pods, and dynamic processes
- Employee, pod, brand, process, assignment, leave, holiday, and conflict APIs
- Deterministic monthly roster generation
- Hard validation for staffing, assignment eligibility, approved leave/unavailability, weekly offs, operating calendars, holidays, and workload limits
- Approved employee preferences used as soft scheduling priorities
- Weekly-off fairness reporting with holiday, leave, weekend, and workload comparisons
- Three comparable roster strategies with coverage, fairness, preference, and conflict metrics
- Pod-lead then manager approval workflow before publication
- Change-impact and eligible-backup proposals for approved leave, availability, weekly-off, comp-off, and assignment changes
- Operating-rule changes automatically revalidate affected rosters and audit before/after coverage
- Targeted in-app notifications, CSV/Excel exports, and deterministic conflict explanations
- Draft, validation, publishing, versioning, and conflict-resolution workflows
- Seeded challenging scenario: Brand A / Rahul / Customer Support plus backup coverage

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

## Backend and PostgreSQL setup

Python 3.11+ and PostgreSQL 16+ are supported. SQLite remains available as a lightweight fallback for isolated tests; use PostgreSQL for the application environment.

```powershell
cd C:\Users\Admin\OneDrive\Building-a-Smart-Roster-Management-System
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
Copy-Item .env.example .env
```

Edit `backend\.env` and set `DATABASE_URL` to match your PostgreSQL username and password:

```text
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@127.0.0.1:5432/datastraw
```

Create the `datastraw` database once (using pgAdmin or `psql`), then run the migration, seed demo data, and start the API:

```powershell
cd C:\Users\Admin\OneDrive\Building-a-Smart-Roster-Management-System\backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe seed.py
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Backend: `http://127.0.0.1:8000`

Interactive Swagger, ReDoc, and OpenAPI schema endpoints are disabled so API details are not publicly exposed.

The checked-in `backend\.env.example` contains placeholders only. Keep real database passwords and JWT secrets in ignored `.env` files; URL-encode reserved characters in passwords before putting them in `DATABASE_URL`.

In this workspace, the DataStraw PostgreSQL cluster uses port `5433` because `5432` is already occupied. Its persistent data directory is `%LOCALAPPDATA%\DataStraw\postgresql19`, and the active connection string is in the ignored `backend\.env`. After a Windows restart, start that cluster with:

```powershell
$pgCtl = "C:\Program Files\PostgreSQL\19\bin\pg_ctl.exe"
$data = "$env:LOCALAPPDATA\DataStraw\postgresql19"
& $pgCtl -D $data -l "$data\postgres.log" -o "-h 127.0.0.1 -p 5433" start
```

Stop it cleanly with `& $pgCtl -D $data -m fast stop`.

### Optional Docker Compose environment

If Docker Desktop is installed, the root Compose file runs both PostgreSQL and the API:

```powershell
cd C:\Users\Admin\OneDrive\Building-a-Smart-Roster-Management-System
Copy-Item .env.example .env
# Replace POSTGRES_PASSWORD and JWT_SECRET in .env with long random values.
docker compose up --build -d
docker compose logs -f api
```

Compose runs Alembic migrations before starting the API and waits for PostgreSQL health. It publishes the database on host port `5434` to avoid conflict with the local PostgreSQL instance; the API is available at `http://127.0.0.1:8000`.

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

```powershell
cd C:\Users\Admin\OneDrive\Building-a-Smart-Roster-Management-System\backend
..\.venv\Scripts\python.exe -m alembic upgrade head
```

In development, the API can create missing local tables and seed demo data at startup. Production runs migrations explicitly and does not auto-create tables or insert demo accounts. To seed a new database intentionally:

```powershell
..\.venv\Scripts\python.exe seed.py
```

PostgreSQL URL format:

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

Provision a managed PostgreSQL database and set `ENVIRONMENT=production`. Run migrations before starting traffic; seeding is explicit. Use HTTPS and a strong random JWT secret.

### Frontend

Update `baseUrl` in `frontend/src/app/core/api.service.ts` to the deployed backend URL, then build and deploy `frontend/dist/frontend` to Azure Static Web Apps, Netlify, Vercel, or a static web server:

```powershell
npm run build
```

## Assessment approach

1. **Relationships:** Employees belong to pods and have many-to-many assignments to brands and processes. Normalised assignment rows carry dates, priority, allocation, and active state.
2. **Roster generation:** The engine opens each process operating day, lets an explicit process calendar override the brand default, filters eligible assignments, honours approved leave and configured weekly offs, rejects shifts beyond an employee's daily-hours limit, and balances workload. Weekly-off preferences are treated as soft preferences and produce warnings when coverage requires using that day.
3. **Single vs. multi-resource brands:** The same assignment table supports both. Minimum staffing comes from the process, so one or multiple eligible employees can satisfy coverage.
4. **Dedicated employee unavailable:** Eligible backup assignments are evaluated; if no backup exists, the engine produces a feasible partial roster and visible staffing conflict.
5. **Conflicts:** Mandatory gaps remain unresolved and critical; preference violations are distinguishable by status and severity. Publishing is blocked for unresolved critical conflicts.
6. **Automation vs. human control:** Deterministic allocation and revalidation are automated. Publishing, leave approval, manual edits, and replacement approval remain human-controlled.
7. **Scaling:** Add database indexes, cache/read replicas, pagination, background roster jobs, and process-by-process workload partitioning; current deterministic allocation is bounded and auditable.

## Known limitations

- The local SQLite database is for development and assessment demonstration; production PostgreSQL is the target.
- The Angular app exposes preference, fairness, notification, roster comparison, approval-history, and export surfaces; a dedicated manager approval-request queue and complete CRUD forms for every configuration entity remain future UI work.
- Google Sheets and email delivery are intentionally disabled; CSV and Excel exports and in-app notifications are available. Conflict explanations are deterministic and do not send employee data to an external AI service.
- Operating-rule changes are recorded and revalidated, but do not automatically fill newly created coverage gaps; managers must review resulting conflicts and proposals.
- Publishing requires completed pod/manager approval and no unresolved critical conflict; warning-level preference conflicts remain visible for review.
