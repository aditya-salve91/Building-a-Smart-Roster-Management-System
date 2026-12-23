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

### Render (single service + PostgreSQL)

The root `render.yaml` Blueprint deploys the Angular frontend and FastAPI API together
behind one HTTPS URL, plus a private Render PostgreSQL database. The container applies
Alembic migrations on startup and creates one administrator using credentials supplied
privately in Render during initial Blueprint setup.

1. Push this repository, including `render.yaml`, to GitHub.
2. In Render, choose **New → Blueprint**, connect the repository, and select its branch.
3. During initial setup, enter the admin email and a unique password of at least 14 bytes
   for `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD`. These are prompted by Render
   and are not stored in the repository.
4. Review the services and deploy. When the web service is healthy, open its `onrender.com`
   URL and log in with the admin credentials you entered.

This Blueprint uses Render's **free** web and Postgres plans for a demo. Free web services
can spin down when idle, and free Postgres databases expire after 30 days. Upgrade the
database to a paid plan before using it for persistent business data. Back up or migrate
any data before changing plans.

The deployed database is private to the Render region and is not the local PostgreSQL
database. The deployment does not seed demo employees or known demo passwords.

Render uses Supabase Auth for sign-in and verifies access tokens against the project's
JWKS endpoint. Set `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, and `SUPABASE_JWKS_URL`
in the web service environment. The Supabase user must have a matching active user record
in the app database (same email); the app database continues to determine the user's role.
Create the initial admin identity in Supabase Auth using the same email configured for
`INITIAL_ADMIN_EMAIL` and the password supplied as `INITIAL_ADMIN_PASSWORD`. For other
accounts, create the identity in Supabase Auth and then provision its matching app
user/role. The Supabase secret key is not needed for login or token verification. Supabase
is the identity provider here; roster data remains in Render PostgreSQL.

### Other hosts

For separate frontend/API hosting, set `CORS_ORIGINS` to the exact frontend HTTPS origin,
set the Angular production API base URL to the API's HTTPS `/api` URL, configure
`DATABASE_URL` and a strong `JWT_SECRET`, run migrations before receiving traffic, and use
HTTPS. The Render Blueprint instead keeps the frontend and API on the same origin.

Build the frontend separately with:

```powershell
cd C:\Users\Admin\OneDrive\Building-a-Smart-Roster-Management-System\frontend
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
