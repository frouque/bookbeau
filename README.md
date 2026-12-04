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

A booking backend for beauty salons. One central API serves many salons: each salon's own website calls it to manage stylists, services, working hours, reservations, client feedback and portfolio media. Clients book without an account and confirm by SMS (Twilio); salons can take a deposit through Stripe Checkout.

**Company:** BookBeau  
**Product:** Beauty Salon Appointment Booking Service  
**Founders:** Farouk Assoum and Amanda De Rosa

## Features

- **Salons and staff:** salons register themselves; the owner adds stylist accounts and manages the service catalog.
- **Reservations:** clients book a stylist without an account and confirm with a code sent by SMS. A stylist can never be double-booked.
- **Reminders:** an SMS is sent 24 hours before the appointment.
- **Deposits:** an optional percentage of the price, paid through Stripe Checkout and refunded if the reservation is cancelled.
- **Feedback and portfolio media** for the salon and each stylist.
- **Failure handling:** SMS and payments are sent by a background worker with retries; staff see the reservations that need attention.

**Tech stack:** FastAPI, SQLAlchemy, Alembic, PostgreSQL, Angular, Docker Compose, Twilio and Stripe. The API contract is [openapi.yaml](openapi.yaml), and the terms we use are in [GLOSSARY.md](GLOSSARY.md).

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
# Copy .env.example to .env, then set POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, JWT_SECRET, and CORS_ORIGINS.
docker compose up --build
```

Compose reads these variables from `.env` and uses them for both the PostgreSQL container and the backend's `DATABASE_URL`. The `.env` file is ignored by Git; do not commit real credentials. If you skip creating `.env`, Compose uses the local-development defaults `bookbeau` for the three database values and an insecure development `JWT_SECRET`. `JWT_SECRET` signs login tokens and must be at least 32 characters. `CORS_ORIGINS` lists the browser origins (the salon websites) allowed to call the API.

The Twilio and Stripe settings in `.env.example` are optional: without them, text messages and deposit checkouts are only logged by the worker (see [Using real Twilio and Stripe test accounts](#using-real-twilio-and-stripe-test-accounts)).

The first build may take several minutes while Docker downloads images and installs dependencies. Keep this terminal open while using the app. Open:

| URL | Description |
|---|---|
| http://localhost:4000 | BookBeau Angular demo frontend |
| http://localhost:8000 | FastAPI backend |
| http://localhost:8000/docs | Interactive API documentation (Swagger UI) |
| http://localhost:8000/redoc | ReDoc API documentation |

The backend runs `alembic upgrade head` before starting FastAPI. If a migration fails, the backend exits instead of starting against an outdated schema.

A `worker` container starts alongside the backend: it sends the SMS and creates the Stripe checkouts the API queues (see [Text messages and deposits](#text-messages-and-deposits)). By default it only logs them; view them with `docker compose logs -f worker`.

### Frontend configuration and local development

The frontend reads `frontend/public/assets/config.json` at startup. Set `apiBaseUrl` to the browser-reachable API URL and `salonId` to the seeded salon's ID. The Compose frontend mounts this file at runtime, so you can change either value without rebuilding the image. The default URL is `http://localhost:8000`; when using Docker from another machine, replace `localhost` with the API's browser-reachable hostname.

For local Angular development, install the frontend dependencies and use its proxy:

```powershell
cd frontend
npm ci
```

Set `apiBaseUrl` to an empty string in `public/assets/config.json` to send API calls through `proxy.conf.json`, then start Angular:

```powershell
npm start
```

The development app is served at http://localhost:4200. For Docker Compose, restore `apiBaseUrl` to the browser-reachable API URL, set the correct `salonId`, then run `docker compose up --build` from the repository root.

After running the demo seeder, use one of the credentials in [Demo Data](#demo-data) to log in. The frontend does not contain seeded salon, staff, service, media, feedback, or reservation data.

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

To also send the queued text messages and deposit checkouts, run the outbox worker in a second terminal with the same environment variables:

```bash
   uv run python -m bookbeau.workers.outbox
```

The app is now running at:

| URL | Description |
|---|---|
| http://127.0.0.1:8000 | API |
| http://127.0.0.1:8000/docs | Interactive Swagger docs |
| http://127.0.0.1:8000/redoc | ReDoc docs |
| http://127.0.0.1:8000/openapi.json | OpenAPI schema |

## Demo Data

To reset the local Compose database and populate it with demo data, run these commands from the repository folder:

```powershell
docker compose down -v
docker compose up -d --build
docker compose exec backend python -m bookbeau.demos.seed_demo
```

> **Warning:** `docker compose down -v` permanently deletes the Compose database volume and all data in it. Use this only for a disposable local database, and back up any data you want to keep.

The seeder creates a "BookBeau Demo Salon" with staff accounts, services, working hours, portfolio images, feedback, and upcoming confirmed bookings. It is safe to rerun and does not replace existing records; other salons in the database are left untouched.

Demo sign-in credentials:

| Account | Email | Password |
|---|---|---|
| Salon owner | `owner@demo.bookbeau.example.com` | `DemoPass123!` |
| Stylist | `ava@demo.bookbeau.example.com` | `DemoPass123!` |
| Stylist | `mia@demo.bookbeau.example.com` | `DemoPass123!` |

Use these credentials only in a local/demo database.

## Running Tests

The tests run against a real PostgreSQL database whose name must end in `_test`; it is created if missing, migrated to the latest schema, and emptied after every test. They never contact Twilio or Stripe. Point `TEST_DATABASE_URL` at it:

```powershell
docker compose up -d db
$env:TEST_DATABASE_URL = "postgresql+psycopg://<db_user>:<db_pw>@localhost:5432/bookbeau_test"
uv run pytest
```

Replace `<db_user>` and `<db_pw>` with `POSTGRES_USER` and `POSTGRES_PASSWORD` from `.env`. The test suite creates the `bookbeau_test` database if it does not exist.

If a native Windows PostgreSQL holds port `5432` (see the note above), run a throwaway database on another port instead:

```powershell
docker run -d --rm --name bookbeau-test-db -e POSTGRES_USER=bookbeau -e POSTGRES_PASSWORD=bookbeau -p 5433:5432 postgres:16-alpine
$env:TEST_DATABASE_URL = "postgresql+psycopg://bookbeau:bookbeau@localhost:5433/bookbeau_test"
uv run pytest
docker stop bookbeau-test-db
```

## Concurrency Race Demonstration

With PostgreSQL available and `TEST_DATABASE_URL` or `DATABASE_URL` configured,
run the before/after slot-race demo:

```powershell
uv run python -m bookbeau.demos.concurrency_demo
```

The script creates an isolated demonstration schema and fires six simultaneous
booking inserts for the same stylist and time. It first shows the unprotected
table allowing all six inserts, then enables the PostgreSQL exclusion
constraint and shows one insert winning with five rejected as overlaps. The
schema is removed when the demonstration finishes.

## OpenAPI Conformance

With the API running, compare its live `/openapi.json` document against the committed
`openapi.yaml` contract:

```powershell
uv run python tests/test_live_openapi_contract.py --base-url http://localhost:8000
```

The check exits non-zero when paths, operations, success responses, security requirements,
or schemas differ.

If port `8000` is served by Docker, rebuild and recreate the backend after contract or route
changes:

```powershell
docker compose up --build -d backend
uv run python tests/test_live_openapi_contract.py --base-url http://localhost:8000
```

## API Overview

All request and response bodies use camelCase JSON. Errors are returned as `{"error": "<code>", "message": "<text>", "correlationId": "<id>"}`; invalid input returns `400 invalid_request`.

Protected routes need an `Authorization: Bearer <accessToken>` header, using the token returned by `POST /salons`, `POST /users/signup` or `POST /users/login`. In Swagger UI, click **Authorize** and paste the token.

One API instance serves many salons. Each salon's frontend is configured with its `salonId`. Public reads and anonymous posts name the salon in the path; signed-in writes act on the caller's own salon; anything addressed by id is checked against the caller's salon.

| Resource | Routes | Who can change it |
|---|---|---|
| Salons | `POST /salons`, `GET/PUT /salons/{salonId}` | Anyone can register a salon; this also creates its owner account and returns a token. Only its owner can update it |
| Users | `POST /users/signup`, `POST /users/login`, `GET /salons/{salonId}/users`, `GET /users/{userId}` | Only the owner can create stylist accounts, in their own salon. Emails are unique across all salons |
| Services | `GET /salons/{salonId}/services`, `POST /services`, `PUT/DELETE /services/{serviceId}` | Owner |
| Stylist services | `GET/PUT /stylists/{stylistId}/services` | That stylist or the owner; only services from their salon's catalog |
| Working hours | `GET/PUT /stylists/{stylistId}/working-hours` | That stylist or the owner |
| Feedback | `GET/POST /salons/{salonId}/feedback`, `GET /stylists/{stylistId}/feedback`, `PUT/DELETE /feedback/{feedbackId}` | Anyone can post; the owner or the stylist it is about can edit or delete |
| Media | `GET /salons/{salonId}/media`, `POST /media`, `GET /stylists/{stylistId}/media`, `PUT/DELETE /media/{mediaId}` | That stylist or the owner; salon-wide posts are owner only |
| Reservations | `POST /reservations`, `POST /reservations/{reservationId}/confirm`, `GET /stylists/{stylistId}/reservations`, `GET /salons/{salonId}/reservations`, `GET/PUT/DELETE /reservations/{reservationId}` | Anyone can book and confirm; the owner or the reservation's stylist can view, reschedule or cancel |
| Deposits | `GET /reservations/{reservationId}/payment`, `POST /reservations/{reservationId}/payment/retry`, `POST /reservations/{reservationId}/payment/waive`, `POST /webhooks/stripe` | Anyone can view; the owner or the reservation's stylist can retry (a checkout or refund) or waive; Stripe calls the webhook |

`GET` routes are public, except the reservation routes that show who booked (`GET /salons/{salonId}/reservations` and `GET /reservations/{reservationId}`). A service, media post, feedback entry or reservation belonging to another salon returns `404`.

### Setting up a salon

1. `POST /salons` with the salon's `name`, `timezone` (e.g. `America/Toronto`), optional `depositPercent`, and an `owner` (`email`, `password`, `displayName`). The response holds the owner's token and the salon's `id`.
2. With the owner's token: add stylists (`POST /users/signup`) and catalog services (`POST /services`).
3. As the owner or each stylist: choose the services they offer (`PUT /stylists/{stylistId}/services`) and set their weekly hours (`PUT /stylists/{stylistId}/working-hours`). The owner can take bookings too.
4. The salon's website uses its `salonId` for the public routes and lets clients book (below).

### Booking flow

1. `POST /reservations` with an `Idempotency-Key` header (e.g. a UUID). Clients are reached by SMS, so `contact` must be `{"type": "phone", "value": "<E.164 number>"}`. The slot must be inside the stylist's working hours (in the salon's time zone) and the stylist must offer the service. The reservation is `pending_verification` and holds its slot for 15 minutes; overlapping bookings get `409 slot_unavailable`. Retrying with the same key and body returns the original reservation; the same key with a different body gets `409 idempotency_key_reused`.
Payment retry and waive operations also require `Idempotency-Key`; matching retries replay the saved HTTP status and body, and reusing a key for a different operation gets `409 idempotency_key_reused`.
2. A 6-digit code is queued for SMS in the same transaction (the outbox worker sends it).
3. `POST /reservations/{reservationId}/confirm` with `{"code": "123456"}` confirms it. After 5 wrong codes, or once the hold runs out, the slot is released. If the salon takes a deposit, the client can pay it once the reservation is confirmed.
4. Staff reschedule with `PUT` or cancel with `DELETE`, sending the `version` they read in an `If-Match` header. A missing header gets `428`; a stale version gets `412`, so a reschedule and a cancel made at the same time can't silently overwrite each other.

`GET /stylists/{stylistId}/reservations` lists a stylist's upcoming taken slots without client details, for booking pages.

Once a confirmed reservation's end time has passed, staff listings show it as `completed`; it can no longer be rescheduled or cancelled.

### Text messages and deposits

`POST /reservations` never calls Twilio or Stripe itself. In the same transaction as the reservation it writes rows to the `outbox` table, and the `worker` container makes the calls. Every Twilio SMS and Stripe checkout/refund retry uses a stable provider `Idempotency-Key` derived from the outbox row (`outbox-{id}-{creation time}`). Temporary failures (network errors, timeouts, rate limits, outages) are retried after 10, 20, 40 and 80 seconds; after 5 attempts, or at once for errors that can never succeed (such as an invalid phone number), the worker gives up. If the database itself is unavailable, the worker waits 2, 4, 8, ... up to 60 seconds between tries.

- **Verification code**: texted right away. Its code is masked in the outbox once sent.
- **Reminder**: when a reservation is confirmed, a reminder is scheduled for 24 hours before the appointment. Rescheduling moves it; cancelling drops it.
- **Deposit**: if the salon's `depositPercent` is above 0, that share of the service's price is recorded with the reservation. Once the reservation is confirmed, the worker creates a Stripe Checkout page for it, so a deposit can't be paid for a booking that was never confirmed. Clients find the page's link with `GET /reservations/{reservationId}/payment` (also included in the reservation). Stripe reports the result to `POST /webhooks/stripe`: paid, or failed if the page expires unpaid after 35 minutes.
- **Refund**: cancelling a reservation (`DELETE`), or letting its hold run out, refunds a paid deposit in full and stops collecting an unpaid one (its status becomes `cancelled`). A client who pays after the reservation was cancelled or its hold ran out is refunded too.

When something fails, the reservation shows `"smsFailed": true` or a `failed` or `refund_failed` payment, and `GET /salons/{salonId}/reservations?needsAttention=true` lists it for the owner and the stylist. The stylist can then contact the client and confirm the reservation for them (`POST /reservations/{reservationId}/confirm` with their token and no code), and retry (`POST /reservations/{reservationId}/payment/retry`) or waive (`POST /reservations/{reservationId}/payment/waive`) the deposit. Retrying a `refund_failed` deposit tries the refund again.

#### Using real Twilio and Stripe test accounts

Set these in `.env`, then restart with `docker compose up --build`:

- **Twilio**: `SMS_BACKEND=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM_NUMBER` from the Twilio console. A trial account can only text numbers you have verified in that console.
- **Stripe**: `PAYMENTS_BACKEND=stripe` and a test-mode `STRIPE_SECRET_KEY` (`sk_test_...`). To receive webhooks locally, start the Stripe CLI too:

  ```powershell
  docker compose --profile stripe up --build
  ```

  It prints a webhook signing secret (`whsec_...`) at startup (also in `docker compose logs stripe-cli`). Put it in `STRIPE_WEBHOOK_SECRET` and restart the backend. Pay with the test card `4242 4242 4242 4242` (any future date and CVC); `4000 0000 0000 0002` is declined.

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