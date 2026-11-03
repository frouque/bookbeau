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

3. Set the PostgreSQL connection URL and apply migrations:

```powershell
   docker compose up -d db
   $env:DATABASE_URL = "postgresql+psycopg://bookbeau:bookbeau@localhost:5432/bookbeau"
   uv run alembic upgrade head
```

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