# bookbeau

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI 0.142.2](https://img.shields.io/badge/FastAPI-0.142.2-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Alembic 1.20.1](https://img.shields.io/badge/Alembic-1.20.1-6BA81E?style=for-the-badge)](https://alembic.sqlalchemy.org/)
[![SQLAlchemy 2.1.6](https://img.shields.io/badge/SQLAlchemy-2.1.6-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org/)
[![Angular 22.2.4](https://img.shields.io/badge/Angular-22.2.4-DD0031?style=for-the-badge&logo=angular&logoColor=white)](https://angular.dev/)
[![TypeScript 6.0.3](https://img.shields.io/badge/TypeScript-6.0.3-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Node.js 22](https://img.shields.io/badge/Node.js-22-5FA04E?style=for-the-badge&logo=nodedotjs&logoColor=white)](https://nodejs.org/)
[![Express 5.3.0](https://img.shields.io/badge/Express-5.3.0-000000?style=for-the-badge&logo=express&logoColor=white)](https://expressjs.com/)

A FastAPI application for managing a beauty salon.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (Python package and project manager)

Install uv:

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

uv will also download a compatible Python version automatically if needed.

## Run with Docker

Install and start [Docker Desktop](https://www.docker.com/products/docker-desktop/), then run these commands from the repository folder:

```powershell
# Copy .env.example to .env, then set POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, and JWT_SECRET.
# Optionally add the Twilio credentials to .env to send reservation verification codes.
docker compose up --build
```

Compose reads these variables from `.env` and uses them for both the PostgreSQL container and the backend's `DATABASE_URL`. The `.env` file is ignored by Git; do not commit real credentials. If you skip creating `.env`, Compose uses the local-development defaults `bookbeau` for the three database values and an insecure development `JWT_SECRET`. `JWT_SECRET` signs login tokens and must be at least 32 characters. Reservation requests require valid `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM_NUMBER` settings; the SMS provider credentials are only needed for that flow.

The first build may take several minutes while Docker downloads images and installs dependencies. Keep this terminal open while using the app. Open:

| URL | Description |
|---|---|
| http://localhost:4000 | Angular frontend |
| http://localhost:8000 | FastAPI backend |
| http://localhost:8000/docs | Interactive API documentation (Swagger UI) |
| http://localhost:8000/redoc | ReDoc API documentation |

The backend runs `alembic upgrade head` before starting FastAPI. If a migration fails, the backend exits instead of starting against an outdated schema.

PostgreSQL is available on port `5432`. It does not serve a web page at that address; connect with a PostgreSQL client such as pgAdmin or DBeaver:

| Setting | Value |
|---|---|
| Host | `localhost` |
| Port | `5432` |
| Database | Value of `POSTGRES_DB` in `.env` |
| Username | Value of `POSTGRES_USER` in `.env` |
| Password | Value of `POSTGRES_PASSWORD` in `.env` |

Stop the services with **Ctrl+C**, then remove the containers and network with:

```powershell
docker compose down
```

## Getting Started

1. Clone the repository and enter the project folder:

```bash
   git clone <your-repo-url>
   cd bookbeau
```

2. Install dependencies:

```bash
   uv sync
```

3. Set the PostgreSQL connection URL and token secret, then apply migrations:

```powershell
   docker compose up -d db
   $env:DATABASE_URL = "postgresql+psycopg://<db_user>:<db_pw>@localhost:5432/bookbeau"
   $env:JWT_SECRET = "any-local-development-secret-of-32-plus-chars"
   uv run alembic upgrade head
```

> Replace `<db_user>` and `<db_pw>` in `DATABASE_URL` with `POSTGRES_USER` and `POSTGRES_PASSWORD` from `.env`. If PostgreSQL is also installed natively on Windows, it may already be listening on port `5432`, and `localhost:5432` will reach it instead of the container (you'll see "password authentication failed"). Stop the Windows PostgreSQL service, or change the left side of the `5432:5432` port mapping in `compose.yaml` and use that port in `DATABASE_URL`.

For subsequent schema changes, create a migration after updating the SQLAlchemy models:

```powershell
   uv run alembic revision --autogenerate -m "describe the schema change"
   uv run alembic upgrade head
```

4. Start the development server:

```bash
   uv run fastapi dev main.py
```

The app is now running at:

| URL | Description |
|---|---|
| http://127.0.0.1:8000 | API |
| http://127.0.0.1:8000/docs | Interactive Swagger docs |
| http://127.0.0.1:8000/redoc | ReDoc docs |
| http://127.0.0.1:8000/openapi.json | OpenAPI schema |

## Demo Data

To reset the local Compose database and populate it with demo data, run these commands from the repository folder in PowerShell:

```powershell
docker compose down -v
docker compose up -d --build
$env:DATABASE_URL = "postgresql+psycopg://<db_user>:<db_pw>@localhost:5432/bookbeau"
$env:JWT_SECRET = "local-development-secret-at-least-32-characters"
uv run python .\src\bookbeau\seed_demo.py
```

> **Warning:** `docker compose down -v` permanently deletes the Compose database volume and all data in it. Use this only for a disposable local database, and back up any data you want to keep. Replace `<db_user>` and `<db_pw>` with `POSTGRES_USER` and `POSTGRES_PASSWORD` from `.env`.

The seeder adds staff accounts, services, working hours, portfolio images, feedback, and upcoming confirmed bookings. It is safe to rerun and does not replace existing records. To avoid mixing sample data with real accounts, it only initializes users when the `users` table is empty (or when its demo owner already exists).

Demo sign-in credentials:

| Account | Email | Password |
|---|---|---|
| Salon owner | `owner@demo.bookbeau.test` | `DemoPass123!` |
| Stylist | `ava@demo.bookbeau.test` | `DemoPass123!` |
| Stylist | `mia@demo.bookbeau.test` | `DemoPass123!` |

Use these credentials only in a local/demo database.

## Running Tests

The tests run against a real PostgreSQL database whose name must end in `_test`; it is created if missing, migrated to the latest schema, and emptied after every test. Point `TEST_DATABASE_URL` at it:

```powershell
docker compose up -d db
$env:TEST_DATABASE_URL = "postgresql+psycopg://<db_user>:<db_pw>@localhost:5432/bookbeau_test"
uv run pytest
```

Replace `<db_user>` and `<db_pw>` with `POSTGRES_USER` and `POSTGRES_PASSWORD` from `.env`. The test suite creates the `bookbeau_test` database if it does not exist.

## API Overview

All request and response bodies use camelCase JSON. Errors are returned as `{"error": "<code>", "message": "<text>"}`; invalid input returns `400 invalid_request`.

Protected routes need an `Authorization: Bearer <accessToken>` header, using the token returned by signup or login. In Swagger UI, click **Authorize** and paste the token.

| Resource | Routes | Who can change it |
|---|---|---|
| Users | `POST /users/signup`, `POST /users/login`, `GET /users`, `GET /users/{userId}` | The first signup becomes the salon owner; after that only the owner can create stylist accounts |
| Services | `GET/POST /services`, `PUT/DELETE /services/{serviceId}` | Owner |
| Stylist services | `GET/PUT /stylists/{stylistId}/services` | That stylist or the owner |
| Working hours | `GET/PUT /stylists/{stylistId}/working-hours` | That stylist or the owner |
| Feedback | `GET/POST /feedback`, `GET /stylists/{stylistId}/feedback`, `PUT/DELETE /feedback/{feedbackId}` | Anyone can post; the owner or the stylist it is about can edit or delete |
| Media | `GET/POST /media`, `GET /stylists/{stylistId}/media`, `PUT/DELETE /media/{mediaId}` | That stylist or the owner; salon-wide posts are owner only |
| Reservations | `GET /reservations`, `GET /reservations/{stylistId}`, `POST /reservations`, `POST /reservations/{reservationId}/verify` | Public customer request; phone verification confirms the reservation |

All `GET` routes are public.

Reservation requests require an `Idempotency-Key` header, a stylist, a service that stylist offers, a future start time with the salon's local UTC offset, and a phone number in E.164 format. The requested service must fit inside the stylist's working hours. The pending slot is held for 10 minutes; the customer confirms it with the six-digit SMS code, with a maximum of five attempts. Overlapping active reservations return `409 reservation_unavailable`.

## Project Setup (from scratch)

How this project was originally created:

```bash
uv init bookbeau
cd bookbeau
uv add "fastapi[standard]"
```

## Managing Dependencies

```bash
uv add <package>        # add a dependency
uv add --dev <package>  # add a dev dependency
uv remove <package>     # remove a dependency
```