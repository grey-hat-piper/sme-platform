# Strategic Merchants Enterprise (s.m.e) - business app

Owner-only web app (GHS). Django REST API + React/Vite frontend, Supabase Postgres (transaction pooler, port 6543), hosted on Vercel.

**Tabs:** Dashboard (sales) · Accounts (cash accounts, transactions, loans & external funds) · Contracts (details, price sheet, payments received) · Customers · Products · Suppliers · Market Prices · Price History.

## How the numbers work
- Each contract has one price sheet: buying (cost) / Director / selling prices per item, VAT % and withholding % (defaults 20 / 3), transport.
- Profit = Director total − (buying total + transport). Shared to departments = (sale − withholding) − Director total.
- Customers pay **sale + VAT − withholding**; payments recorded on a contract are income on the chosen cash account, and the contract is marked *paid* once covered.
- Stores and suppliers are the same list. Suppliers with price tracking on are the columns of Market Prices; the average feeds the sheets.
- Everything on dashboards/totals is derived from the entered data, never stored twice.

## Local development
```
copy .env.example .env          # set the password in DATABASE_URL and OWNER_PASSCODE_HASH
cd backend
python -m venv .venv ; .venv\Scripts\activate
pip install -r requirements.txt
python db_check.py              # must print "Connected OK"
python manage.py migrate
python manage.py test apps      # in-memory SQLite, never touches Supabase
python manage.py runserver
# second terminal
cd frontend ; npm install ; npm run dev
```
`/api/health/` reports database, pending migrations and passcode status (`ready: true` = good).

## Deploying (Vercel)
One project, repo root, two services in `vercel.json` (Django at `/api/*`, Vite for the rest). Environment variables: `DATABASE_URL` (port 6543), `DJANGO_SECRET_KEY`, `OWNER_PASSCODE_HASH`. After pulling code with new migrations, run `python manage.py migrate` locally (it uses the same Supabase database).
