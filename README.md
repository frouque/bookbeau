# bookbeau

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
# Edit .env and set POSTGRES_DB, POSTGRES_USER, and POSTGRES_PASSWORD.
docker compose up --build
```

Compose reads these variables from `.env` and uses them for both the PostgreSQL container and the backend's `DATABASE_URL`. The `.env` file is ignored by Git; do not commit real passwords. If you skip creating `.env`, Compose uses the local-development defaults `bookbeau` for all three values.

The first build may take several minutes while Docker downloads images and installs dependencies. Keep this terminal open while using the app. Open:

| URL | Description |
|---|---|
| http://localhost:4000 | Angular frontend |
| http://localhost:8000 | FastAPI backend |
| http://localhost:8000/docs | Interactive API documentation (Swagger UI) |
| http://localhost:8000/redoc | ReDoc API documentation |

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

3. Start the development server:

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