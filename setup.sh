#!/usr/bin/env bash
# One-command local setup (macOS/Linux). Run from repo root: ./setup.sh   (needs .env with DATABASE_URL)
set -euo pipefail
[ -f .env ] || { echo "Create .env first (cp .env.example .env) and set DATABASE_URL"; exit 1; }
set -a; . ./.env; set +a
cd backend
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python manage.py makemigrations core finance contracts procurement billing sheets
.venv/bin/python manage.py migrate
.venv/bin/python manage.py test apps
echo "Done. If tests passed: git add -A && git commit -m 'Add migrations' && git push"
