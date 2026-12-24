# Installation Guide - DA.HEMA Intelligence

Two paths: Windows with PowerShell (the primary path) and Linux/macOS. No paid
tool is required for either.

**Verified environment:** Python 3.10.12 on Linux, dependencies installed from
`requirements.txt`, 28 tests passing, service started and exercised over HTTP.
The Windows commands below are the same commands, written for PowerShell; they
are the documented path for the owner's machine, not an environment the build
verified.

---

## A. Windows (PowerShell)

### A1. Install the prerequisites

1. **Python 3.11 or newer** from python.org. During setup tick *Add python.exe to PATH*.
2. **Git for Windows** from git-scm.com.

Check them:

```powershell
python --version
git --version
```

### A2. Get the code

```powershell
cd D:\
mkdir DA.HEMA -ErrorAction SilentlyContinue
cd D:\DA.HEMA
git clone https://github.com/almdawyabrahym0-pixel/DA.HEMA-INTELLIGENCE.git
cd DA.HEMA-INTELLIGENCE
```

If the repository is not published yet, copy the project folder instead and
continue from the same directory.

### A3. Create the virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks the activation script, allow it for the current user once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

### A4. Install the dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

All packages are free and open source. Nothing here needs an account, a key or a
subscription.

### A5. Configure

```powershell
Copy-Item .env.example .env
```

Defaults are fine for local use: SQLite file `dahema_dev.db`, log level INFO.
The database file is created automatically on first run and is ignored by git.

### A6. Run the tests

```powershell
python -m pytest -v
```

Expected: `110 passed`. If a test fails, the failure output names the file and the
assertion; do not proceed until it passes.

### A7. Create the database schema

```powershell
python -m alembic upgrade head
python scripts\seed_reference_data.py
```

The first command creates the eleven identity and audit tables in the SQLite
file. The second loads the permission catalogue and the seven system roles; it
is idempotent, so running it again changes nothing. Expected output on a fresh
database:

```
permissions created: 16
system roles created: 7
role grants created: 68
```

To undo the schema entirely: `python -m alembic downgrade base`.

### A7b. Create your own account

```powershell
python scripts\create_owner.py
```

Or double-click `create-owner.bat`. It asks for an email, your name, an
organisation name and a password typed twice (not shown). Running it again with
the same email changes nothing.

### A7c. Forgot the password

Double-click `reset-password.bat`, or:

```powershell
python scripts\create_owner.py --reset-password --email you@example.com
```

It asks for the new password twice, hashes it, and signs out every open session
for that account. It never prints or stores the password.

To check which database file the API is actually reading, open
`http://127.0.0.1:8000/api/v1/meta`: `database.path` is the absolute path.

### A8. Start the service

```powershell
python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

Open <http://127.0.0.1:8000/> in a browser. Useful addresses:

| Address | What it is |
| --- | --- |
| `/` | Service identity |
| `/health` | Liveness |
| `/health/ready` | Readiness, including a real database check |
| `/api/v1/meta` | Build and capability metadata |
| `/docs` | Interactive API documentation |
| `/redoc` | Alternative API reference |

Or from a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/health/ready
python scripts\smoke_test.py http://127.0.0.1:8000
```

The smoke test prints one PASS/FAIL line per check and exits non-zero if any
check fails.

### A9. Stop the service

`Ctrl + C` in the window running uvicorn.

---

## B. Linux / macOS

```bash
git clone https://github.com/almdawyabrahym0-pixel/DA.HEMA-INTELLIGENCE.git
cd DA.HEMA-INTELLIGENCE
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -v
python -m alembic upgrade head
python scripts/seed_reference_data.py
./scripts/run_dev.sh
```

---

## C. Optional: PostgreSQL instead of SQLite

SQLite needs nothing. To use PostgreSQL (free and open source):

1. Install PostgreSQL 16 and create a database:

```sql
CREATE USER dahema WITH PASSWORD 'dahema';
CREATE DATABASE dahema OWNER dahema;
```

2. Point the configuration at it in `.env`:

```
DAHEMA_DATABASE_URL=postgresql://dahema:dahema@localhost:5432/dahema
```

3. Install a driver (free): `pip install "psycopg[binary]"`.

The readiness endpoint will then check PostgreSQL instead of SQLite. No schema
exists yet, so this only proves connectivity in Phase 0.

---

## D. Optional: Docker Compose

`docker-compose.yml` brings up the API and PostgreSQL together:

```bash
docker compose up --build
```

**Status: not verified.** Docker was not available in the environment where
Phase 0 was built, so this path is untested. Prefer the virtual environment path
above until someone confirms it.

---

## E. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `python` not recognised | Python not on PATH | Reinstall Python with *Add to PATH*, or use `py -3`. |
| `Activate.ps1 cannot be loaded` | PowerShell execution policy | Run the `Set-ExecutionPolicy` line in A3. |
| `ModuleNotFoundError: app` | Started uvicorn without `--app-dir backend` | Add `--app-dir backend`, or run from the `backend` folder. |
| `ModuleNotFoundError: fastapi` | Virtual environment not activated | Activate `.venv`, reinstall from `requirements.txt`. |
| `/health/ready` returns 503 | Database unreachable | Check `DAHEMA_DATABASE_URL`; for SQLite check the folder exists and is writable. |
| Port 8000 already in use | Another process | Use `--port 8001`. |
| Tests fail with a database error | A stale `.db` file in the project root | Delete `dahema_dev.db` and rerun. |

---

## F. What this installation gives you today

A running API with health probes and documentation. The business modules,
authentication and the website arrive in later phases; see
[DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md). The API currently has no
authentication, so keep it on localhost.
