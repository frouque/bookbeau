# BookBeau demo frontend

This Angular app is a thin client for the BookBeau HTTP API. It reads salon,
staff, service, media, feedback, and reservation data from the backend.

## Local development

Install dependencies and set `apiBaseUrl` to an empty string in
`public/assets/config.json`. The Angular dev-server proxy then forwards API
requests to `http://localhost:8000`.

```powershell
npm ci
npm start
```

Open http://localhost:4200. Set `salonId` in the same config file to the ID of
the salon to display.

## Docker Compose

From the repository root, configure `frontend/public/assets/config.json` with
the browser-reachable API URL and salon ID, then run:

```powershell
docker compose up --build
```

The frontend is served by nginx at http://localhost:4000. Compose mounts the
runtime config file into the container, so changing the API URL or salon ID
does not require rebuilding the image.

Seeded login credentials are documented in the repository
[Demo Data section](../README.md#demo-data).
