# Ticket Track

An asynchronous Telegram bot that monitors train and bus ticket availability in Uzbekistan. Users choose a route and travel date, then receive notifications when seats appear, decrease, or sell out, reducing repeated manual searches on ticket websites.

The application runs as two Python processes: an **Aiogram bot** for user interaction and a **background worker** for polling. They share PostgreSQL through SQLAlchemy; Redis provides a cooldown for manual subscription checks. The interface supports Uzbek, Russian, and English.

## Features

- Search train and bus availability and follow links to the providers' booking pages.
- Create, pause, restore, archive, and delete personal tracking subscriptions.
- Poll each unique route/date once per worker cycle and reuse results across subscriptions.
- Compare saved snapshots and send localized availability notifications.
- Deactivate expired subscriptions using Uzbekistan time (UTC+5).
- Apply a Redis-backed 60-second cooldown to manual subscription checks.
- Admin commands for user plans, statistics, and messaging; free/standard creation limits of 1/5 active subscriptions.

## Architecture

```mermaid
flowchart LR
    U[Telegram user] <--> B[Aiogram bot]
    B <--> P[(PostgreSQL)]
    B <--> R[(Redis cooldowns)]
    B --> E[Railway and Avtoticket APIs]
    W[Async polling worker] <--> P
    W --> E
    W -->|Telegram notifications| U
```

- `bot/`: handlers, keyboards, and shared settings in `bot/core/config.py`.
- `tracker/`: HTTP clients and the polling loop in `scheduler.py`.
- `shared/`: ORM models, session factory, translations, station data, and Alembic migrations.
- `tests/`: state comparisons, polling/persistence, ownership checks, configuration, and entry-point regressions.

## How It Works

1. A user selects a transport type, route, and date. The bot saves a subscription and an empty state record in PostgreSQL.
2. The worker expires old subscriptions and groups active ones by transport, route, and date.
3. HTTPX retrieves availability from the providers. Railway requests use a CSRF session and up to three attempts with exponential backoff.
4. Results are normalized and compared with each subscription's last snapshot. When a client reports a failed fetch, the worker preserves the previous snapshot for that transport. Unexpected provider payload shapes still require validation against the live APIs.
5. The first poll establishes a baseline without sending an alert. Later polls notify about newly available seats, decreasing counts, and partial or complete sell-outs, then persist the current snapshot.
6. After a cycle finishes, the worker waits 600 seconds before the next cycle.

Redis stores temporary manual-check cooldowns. Conversation state uses Aiogram's in-memory storage; Redis is not a task queue. Ordinary increases in an already available seat class and price-only changes do not generate alerts.

## Tech Stack

Python 3.12 · Aiogram 3 · HTTPX · PostgreSQL 16 · SQLAlchemy 2 (asyncpg) · Alembic (psycopg2) · Redis · Docker Compose · pytest · Ruff

## Database & Migrations

The schema contains `users`, `subscriptions`, and `subscription_states`. Foreign keys link users to subscriptions and subscriptions to JSON snapshots. Indexes support filtering active subscriptions by date and active users.

```bash
alembic heads
alembic history
alembic upgrade head
alembic check
```

Run migrations **before** starting the bot and worker. Tables are not created automatically at application startup. Sessions use async context managers; writes commit explicitly and uncommitted work is rolled back when the session closes. Keep database backups before applying migrations to an existing deployment.

## Local Development

Use Python 3.12 and Docker Compose, or provide PostgreSQL and Redis yourself. Run commands from the repository root.

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
cp .env.example .env
# PowerShell alternative: Copy-Item .env.example .env
```

Edit `.env` before starting:

| Variable | Purpose |
| --- | --- |
| `BOT_TOKEN` | Required Telegram token from BotFather. |
| `ADMIN_ID` | Required positive Telegram user ID for admin access and alerts. |
| `ADMIN_USERNAME` | Required admin username without `@`, shown in plan-limit messages. |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Database address; defaults to `localhost:5432`. |
| `POSTGRES_USER`, `POSTGRES_DB` | Database role and name; both default to `ticket_track`. |
| `POSTGRES_PASSWORD` | Required nonempty database password. Replace the example value for deployment. |
| `SQL_ECHO` | SQL statement logging; defaults to `false`. |
| `REDIS_HOST`, `REDIS_PORT` | Redis address; defaults to `localhost:6379`. |

Database URLs are built from the `POSTGRES_*` fields; there is no `DATABASE_URL` environment setting. The example Telegram values are placeholders, not usable credentials. Never commit `.env` or database exports. The admin must start a chat with the bot before it can send startup notifications.

```bash
docker compose up -d --wait db redis
alembic upgrade head
python -m bot.main
# In a second activated terminal:
python -m tracker.main
```

`python -m tracker.avtoticket` is a standalone bus API diagnostic using today's date and a sample route. It makes a real external request. `python -m bot.check_subs` prints stored subscriptions for local diagnostics.

## Docker

Development Compose mounts source directories and publishes PostgreSQL/Redis only on `127.0.0.1`. Application containers use `db:5432` and `redis:6379`, overriding the host addresses in `.env`.

```bash
docker compose config --quiet
docker compose build
docker compose up -d --wait db redis
docker compose run --rm bot alembic upgrade head
docker compose up -d bot tracker
```

Production Compose uses PostgreSQL managed separately on the Docker host. It contains only the bot, tracker, and Redis, publishes no host ports, and sets bot/worker resource limits. Source code is built into the images. The bot waits for Redis health; Compose does not manage or wait for the external database. Redis cooldown data is disposable and is not persisted.

Set `POSTGRES_HOST=host.docker.internal` in the production `.env`, along with the host PostgreSQL port, database, user, and password. Both application services map this hostname to Docker's host gateway through `extra_hosts`; production reads all `POSTGRES_*` settings from `.env`. PostgreSQL must already be running and accept authenticated connections from the Docker network on a reachable host interface. A PostgreSQL listener bound only to `127.0.0.1` on a Linux host is not reachable through this gateway. Restrict database access to the intended Docker network rather than exposing it publicly. See Docker's [host-gateway documentation](https://docs.docker.com/reference/cli/dockerd/#configure-host-gateway-ip).

```bash
docker compose -f docker-compose.prod.yml config --quiet
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d --wait redis
docker compose -f docker-compose.prod.yml run --rm bot alembic upgrade head
docker compose -f docker-compose.prod.yml up -d bot tracker
```

Use one Compose variant at a time. Redis has no authentication and is intended for the private Compose network; do not publish it externally. The deployment still needs host security, secret management, backups, and operational monitoring. No automatic migration or application liveness healthcheck is provided. Development PostgreSQL data is kept in a named volume (`docker compose down -v` deletes it); production database storage and backups are managed outside Compose. Removing the production `db` service does not migrate any existing container database: transfer and verify its data separately before switching to the host database, and retain its old volume until that is complete.

## Testing

Tests use real PostgreSQL in a fresh temporary schema per test. Telegram, provider HTTP calls, and Redis cooldown operations are mocked at their boundaries; no real Telegram credentials or provider access are required. Test settings override application credentials and do not use the database in `.env`.

Start a separate disposable database:

```bash
docker run -d --name ticket-track-test-db -p 127.0.0.1:55432:5432 -e POSTGRES_USER=ticket_track_test -e POSTGRES_PASSWORD=test-only-password -e POSTGRES_DB=ticket_track_test postgres:16-alpine
# Wait until this reports accepting connections:
docker exec ticket-track-test-db pg_isready -U ticket_track_test -d ticket_track_test
ruff check .
ruff format --check .
pytest
# Remove only the disposable test container when finished:
docker rm -f ticket-track-test-db
```

For another dedicated test database, set `TEST_DATABASE_URL` to its `postgresql+asyncpg://...` URL. Its user needs permission to create/drop schemas. Do not point tests at production. Configuration and state-comparison tests can run without PostgreSQL: `pytest tests/test_config.py tests/test_tracking.py -k 'required_secrets or database_urls or state_changes'`.

GitHub Actions runs Ruff, formatting checks, pytest with PostgreSQL, Alembic upgrade/model comparison, and validation of both Compose files. Historical migration files are excluded from formatting to preserve their existing source.

## Project Status

A supporting engineering portfolio project with working bot and monitoring flows, not a ticket booking service. Provider APIs can change or reject requests; live Telegram delivery and current provider compatibility require a configured deployment to verify.

Notifications are best-effort: the worker logs send failures and still saves the new snapshot, so failed alerts are not durably retried. Run one bot and one worker instance; no distributed coordination is implemented. Plan limits apply when creating subscriptions; restoring paused subscriptions can exceed those limits. Some UI/admin text remains untranslated. There is no repeatable benchmark suite, and this repository makes no verified response-time or memory claims.

Runtime dependency versions are preserved from the existing project. The pinned Aiogram release was reported as yanked by pip during validation; review that upstream release before deploying.

Licensed under the [MIT License](LICENSE).
