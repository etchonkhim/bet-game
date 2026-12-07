# Table Stakes

A mobile-first, installable PWA companion for a physical card game. It records
the shared pot, bets, votes and player net totals; it does not handle real money
or cards.

## Local development

The backend uses Django, PostgreSQL, Redis and Django Channels. The current
Docker image uses Python 3.12.
The repository's Docker Compose setup provides the `web`, `db` and `redis`
services:

```powershell
docker compose up --build
```

In another terminal, run the Vite frontend:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies REST and WebSocket traffic to the
Daphne ASGI server on port 8000. Compose uses development-only database
credentials and a development secret key; replace them before any deployment.
The Compose development configuration trusts localhost and the LAN origin
`http://192.168.88.254:5173` for CSRF. If your computer's LAN IP changes, update
`DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` in `docker-compose.yml`
to match the new address before recreating the web container.

To run checks:

```powershell
Set-Location frontend
npm test
npm run build
Set-Location ..
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

To run the backend suite against the Compose PostgreSQL database (including the
row-lock concurrency test), first start Compose, then run:

```powershell
docker compose exec -T web python -m pytest
```

## Verified setup

- Game migrations are present and apply automatically when the Compose web
  service starts.
- `manage.py check` and `makemigrations --check --dry-run` pass.
- The backend suite passes against both SQLite and Compose PostgreSQL. SQLite
  skips the concurrency test because SQLite does not enforce row locks.
- The Compose stack was built and started successfully; PostgreSQL and Redis
  reported healthy, Django applied migrations, and the HTTP endpoint responded.
- Frontend tests and the production build pass.

The Windows host has no Python 3.12 executable. The existing `.venv` uses
Python 3.10.11 and was used for local checks; the verified Compose container
uses Python 3.12.16. Python 3.13 and 3.14 are installed on the host, but the
project dependencies are not installed into those interpreters. The project
instructions specify Python 3.14, while the checked-in Dockerfile is still
pinned to Python 3.12; this validation confirms the existing 3.12 image and
does not certify Python 3.14 compatibility.
