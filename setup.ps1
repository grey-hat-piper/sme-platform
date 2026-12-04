# One-command local setup for Windows PowerShell. Run from the repo root:  .\setup.ps1
# Needs Python 3.11+ and a .env file (copy .env.example) with DATABASE_URL filled in.
$ErrorActionPreference = "Stop"
if (-not (Test-Path .env)) { Write-Error "Create .env first: copy .env.example .env, then set DATABASE_URL"; exit 1 }
Get-Content .env | Where-Object { $_ -match '^\s*[^#\s][^=]*=' } | ForEach-Object {
  $k, $v = $_ -split '=', 2; Set-Item -Path "Env:$($k.Trim())" -Value $v.Trim() }
Set-Location backend
if (-not (Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt
& .\.venv\Scripts\python.exe manage.py makemigrations core finance contracts procurement billing sheets
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py test apps
Write-Host "`nDone. If tests passed: git add -A; git commit -m 'Add migrations'; git push"
