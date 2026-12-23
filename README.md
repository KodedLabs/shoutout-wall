# Shoutout Wall

An end-of-year wall for shoutouts. People post from their phones, and each message drops onto the big screen as it arrives.

| Page | What it is for |
| --- | --- |
| `/` | Post a shoutout and read recent ones |
| `/wall` | The big screen, showing the newest ten |
| `/admin` | Delete shoutouts (needs `ADMIN_TOKEN`) |

FastAPI and PostgreSQL on the server. Plain HTML, CSS and JavaScript in `frontend/`, with no build step.

## Run it locally

You need Python 3.12 or newer and a PostgreSQL server.

```sh
createdb shoutout_wall
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

export DATABASE_URL="postgres://$USER@localhost:5432/shoutout_wall"
export ADMIN_TOKEN=pick-something
.venv/bin/uvicorn app.main:app --reload --timeout-graceful-shutdown 2
```

Open http://localhost:8000 and http://localhost:8000/wall. The table is created on first start.

## Tests

The tests drop and recreate the `shoutouts` table, so give them their own database:

```sh
createdb shoutout_test
TEST_DATABASE_URL="postgres://$USER@localhost:5432/shoutout_test" .venv/bin/python -m pytest
```

## Settings

| Variable | Needed | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `ADMIN_TOKEN` | No | Turns on `/admin`. While it is unset, every admin request is refused |
| `ENVIRONMENT` | No | Label in the logs, `production` by default |

`GET /healthz` says the process is up. `GET /readyz` also checks the database and returns 503 when it is unusable.

## Deploy with Ship

[Ship](https://github.com/Koded0214h/ship) puts the app on your own server with Docker Compose, PostgreSQL and Nginx:

```sh
ship init
ship connect
ship deploy --no-ai
```

Ship finds PostgreSQL through `.env.example`, so keep that file. It writes `DATABASE_URL` on the server for you.

### Turn on the admin page

Your local `.env` is never uploaded, so add the token on the server. Replace `shoutout-wall` if you gave the app another name in `ship init`:

```sh
cd ~/ship/shoutout-wall
echo "ADMIN_TOKEN=$(openssl rand -hex 24)" >> .env
docker compose up -d --force-recreate app nginx
grep ADMIN_TOKEN .env
```

Nginx is recreated too because it only looks up the app's address when it starts.

## Known limits

- **One process only.** Live updates and rate limits are kept in memory. A second worker would not see them.
- **No HTTPS.** Ship serves plain HTTP for now, so the admin token crosses the network unencrypted. Use a token you use nowhere else.
- **Anyone with the link can post.** There is no approval step. Each address can post 12 shoutouts at once, then one every 5 seconds.
- **About 300 open pages at a time.** Pages past that show recent shoutouts only once a place frees up.
- **Trusts `X-Real-IP`.** That is safe behind Ship's Nginx, but not if the app is exposed directly.

## Font

[Anybody](https://github.com/Etcetera-Type-Co/Anybody), under the SIL Open Font License. See `frontend/fonts/OFL.txt`.
