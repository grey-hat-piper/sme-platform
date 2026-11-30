# Strategic Merchants Enterprise - Business Platform

Django REST API (authoritative business logic) + React/Vite frontend, on Supabase (Postgres, Auth, Storage) and Vercel.
See `docs/ARCHITECTURE.md`. Currently: **Phase 1 - Foundation & Financial Core**.

## Setup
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
In Supabase: Authentication -> disable "Allow new users to sign up", then add the owner user manually.
## Documents (Supabase Storage)
Create a **private** bucket named `sme-documents` and set `SUPABASE_SERVICE_ROLE_KEY` (server only, never in the frontend).

## Migrations
Commit the generated `migrations/` folders (`core`, `finance`, `contracts`, `procurement`). After pulling Phase 2/3 run `python manage.py makemigrations contracts procurement && python manage.py migrate`.

## Deploying on Vercel (multi-service)
One Vercel project, repo root, two services declared in `vercel.json`: `backend` (Django, served at `/api/*`) and
`frontend` (Vite, everything else). Set in Vercel project env vars: `DATABASE_URL`, `DJANGO_SECRET_KEY`,
`SUPABASE_URL`, `OWNER_EMAILS`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` (and `SUPABASE_JWT_SECRET`
only for legacy HS256 projects). Local full-stack run: `vercel dev`.