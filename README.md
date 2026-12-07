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
credentials and a development secret key; do not expose it to the internet.
The Compose development configuration trusts localhost and the LAN origin
`http://192.168.88.254:5173` for CSRF. If your computer's LAN IP changes, update
`DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` in `docker-compose.yml`
to match the new address before recreating the web container.

## Production on OCI with host Nginx

The production Compose file builds both the Django/Channels backend and the
frontend. It binds only the frontend to `127.0.0.1:8080`; PostgreSQL and Redis
are not published on host ports. Keep TLS termination on the existing host
Nginx and proxy `betgame.baroo.shop` to this local frontend port. This keeps
the existing `baroo.shop` and `develop.baroo.shop` routes separate.

From the repository directory on the server:

```sh
cp .env.production.example .env.production
```

The example sets `DOMAIN=betgame.baroo.shop`. Before starting the stack, create
an A record for `betgame.baroo.shop` pointing to the OCI server's public IP.
Edit `.env.production` and replace both placeholder secrets with unique random
values. Generate a Django secret with:

```sh
python3 -c "import secrets; print(secrets.token_urlsafe(50))"
```

Generate a separate value the same way for `POSTGRES_PASSWORD`.

Start the production stack:

```sh
docker compose -p table-stakes-prod --env-file .env.production -f docker-compose.prod.yml up -d --build
```

Create and enable a separate HTTP Nginx virtual host for
`betgame.baroo.shop`, keeping the existing `baroo.shop` and
`develop.baroo.shop` virtual hosts unchanged. Certbot's Nginx installer needs
an enabled server block whose `server_name` matches the domain before it can
install a certificate. For example, create
`/etc/nginx/sites-available/betgame.baroo.shop` with:

```nginx
server {
    listen 80;
    server_name betgame.baroo.shop;

    location /ws/ {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 3600s;
    }

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Enable the site using your Nginx site layout (on Ubuntu/Debian, link it into
`/etc/nginx/sites-enabled/`), then validate and reload Nginx:

```sh
sudo nginx -t
sudo systemctl reload nginx
```

After the DNS record resolves and public port 80 reaches the server, request
and install the certificate:

```sh
sudo certbot --nginx -d betgame.baroo.shop
```

If Certbot has already issued the certificate but reported that it could not
find a matching server block, create and enable the HTTP host above, reload
Nginx, then install the existing certificate with:

```sh
sudo certbot install --cert-name betgame.baroo.shop
```

Certbot will add TLS configuration to the matching host. Check that the HTTPS
server block retains the `/ws/` and `/` proxy locations above and forwards
`X-Forwarded-Proto $scheme` so Django can enforce secure cookies and HTTPS.
Allow public inbound traffic only on ports 80 and 443; do not open 8000, 5432,
or 6379. Useful Compose commands:

```sh
docker compose -p table-stakes-prod --env-file .env.production -f docker-compose.prod.yml ps
docker compose -p table-stakes-prod --env-file .env.production -f docker-compose.prod.yml logs -f web
docker compose -p table-stakes-prod --env-file .env.production -f docker-compose.prod.yml down
```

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
