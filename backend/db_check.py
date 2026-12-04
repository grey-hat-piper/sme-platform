"""Connection check, same method as Supabase's own snippet: psycopg2 + python-dotenv + DATABASE_URL (pooler, port 6543).
Run from backend/:  python db_check.py"""
import os

import psycopg2
from dotenv import load_dotenv

load_dotenv()  # backend/.env
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise SystemExit("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")

connection = psycopg2.connect(DATABASE_URL)
with connection.cursor() as cur:
    cur.execute("select current_user, current_database(), inet_server_port()")
    user, db, _ = cur.fetchone()
    cur.execute("select count(*) from information_schema.tables where table_schema = 'public'")
    tables = cur.fetchone()[0]
print(f"Connected OK as {user} to '{db}'. Tables in public schema: {tables}")
connection.close()
