# bookbeau

A FastAPI application for <short description of what bookbeau does>.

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