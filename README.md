# Strategic Merchants Enterprise - Business Platform

Django REST API (authoritative business logic) + React/Vite frontend, on Supabase (Postgres, Auth, Storage) and Vercel.
See `docs/ARCHITECTURE.md`. Currently: **Phase 1 - Foundation & Financial Core**.

## Local development (all commands from the repo; database = Supabase transaction pooler, port 6543)
```powershell
copy .env.example .env                # then set the password in DATABASE_URL (percent-encode special characters)
cd backend
python -m venv .venv ; .venv\Scripts\activate
pip install -r requirements.txt       # includes psycopg2-binary and python-dotenv
python db_check.py                    # must print "Connected OK"
python manage.py makemigrations core finance contracts procurement billing sheets
python manage.py migrate
python manage.py test apps            # runs on in-memory SQLite, never touches Supabase
python manage.py runserver
# second terminal
cd frontend ; npm install ; npm run dev
```
Check a deployment any time at `/api/health/` (`ready: true` means DB + migrations + passcode are OK).

Login is a single owner passcode: set `OWNER_PASSCODE_HASH` (never the passcode itself) in `.env` / Vercel. Supabase is used for the database and document storage only.
## Documents (Supabase Storage)
Create a **private** bucket named `sme-documents` and set `SUPABASE_SERVICE_ROLE_KEY` (server only, never in the frontend).

## Migrations
Commit the generated `migrations/` folders (`core`, `finance`, `contracts`, `procurement`, `billing`, `sheets`). After pulling new code run `python manage.py makemigrations` then `python manage.py migrate`.

## Deploying on Vercel (multi-service)
One Vercel project, repo root, two services declared in `vercel.json`: `backend` (Django, served at `/api/*`) and
`frontend` (Vite, everything else). Set in Vercel project env vars: `DATABASE_URL`, `DJANGO_SECRET_KEY`,
`SUPABASE_URL`, `OWNER_PASSCODE_HASH`, `SUPABASE_SERVICE_ROLE_KEY` (documents). Local full-stack run: `vercel dev`.