# Strategic Merchants Enterprise - Business Platform

Django REST API (authoritative business logic) + React/Vite frontend, on Supabase (Postgres, Auth, Storage) and Vercel.
See `docs/ARCHITECTURE.md`. Currently: **Phase 1 - Foundation & Financial Core**.

## Quick setup
Windows: `copy .env.example .env`, set `DATABASE_URL`, then `.\setup.ps1` (creates the venv, installs, makes migrations, migrates, runs tests).
macOS/Linux: same with `./setup.sh`. Check a deployment any time at `/api/health/` (`ready: true` means DB + migrations + passcode are OK).

## Manual setup
```bash
cp .env.example .env          # fill DATABASE_URL (Supabase DB password), OWNER_EMAILS
# Backend
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export $(grep -v '^#' ../.env | xargs)
python manage.py makemigrations core finance   # first run: generates migrations, commit them
python manage.py migrate
python manage.py test apps                      # runs on SQLite if DATABASE_URL is unset: unset it for tests
python manage.py runserver
# Frontend
cd ../frontend && npm install && npm run dev
```
Login is a single owner passcode: set `OWNER_PASSCODE_HASH` (never the passcode itself) in `.env` / Vercel. Supabase is used for the database and document storage only.
## Documents (Supabase Storage)
Create a **private** bucket named `sme-documents` and set `SUPABASE_SERVICE_ROLE_KEY` (server only, never in the frontend).

## Migrations
Commit the generated `migrations/` folders (`core`, `finance`, `contracts`, `procurement`). After pulling Phase 2/3 run `python manage.py makemigrations contracts procurement && python manage.py migrate`.

## Deploying on Vercel (multi-service)
One Vercel project, repo root, two services declared in `vercel.json`: `backend` (Django, served at `/api/*`) and
`frontend` (Vite, everything else). Set in Vercel project env vars: `DATABASE_URL`, `DJANGO_SECRET_KEY`,
`SUPABASE_URL`, `OWNER_PASSCODE_HASH`, `SUPABASE_SERVICE_ROLE_KEY` (documents). Local full-stack run: `vercel dev`.