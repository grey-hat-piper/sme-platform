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
Vercel project root directory is `frontend/`; env vars `VITE_SUPABASE_URL` / `VITE_SUPABASE_PUBLISHABLE_KEY` are set. Set `VITE_API_URL` once the Django API is hosted.
