You are adding a demo frontend for "BookBeau Demo Salon", a beauty salon appointment booking backend (FastAPI + PostgreSQL), to an EXISTING Angular project. The frontend exists only for demonstrating and testing the backend. It is a thin client.

## Existing project
- An Angular project is already set up in this repo. Inspect /frontend.

## Hard rules
1. NO BUSINESS LOGIC in the frontend. It must not:
   - compute availability, detect conflicts, or check whether a slot is free
   - calculate prices, deposits, end times, or rating averages
   - decide which user may do what (the backend enforces authorization)
   - validate beyond basic HTML/Angular built-in validators (required, email, min/max)
   - retry failed calls automatically (no RxJS retry/retryWhen on any call)
2. The frontend only (a) sends user input to the backend API and (b) renders whatever the API returns. Show backend error responses (status code, error message, correlation ID if present) verbatim in a visible error banner, so rejected requests (401, 403, 409, 422) are clearly visible in demos.
3. NO HARDCODED DEMO DATA in the frontend. Salon name, stylists, services, prices, feedback, media, and reservations all come from API calls. The data originates from the backend seed script, which I run separately.
4. Do NOT modify the backend code. If you need an endpoint that does not exist, list it in a "Backend gaps" section at the end of your answer instead of inventing logic client-side.
5. You may add new data into the demo seed script to add flavour to the website, but do not remove anything pre-existing.
6. Do not access the database directly. Only call the HTTP API.
7. No secrets in the code. The API base URL comes from the Angular environment files (src/environments/*) or a runtime config file (see Deployment).

## Source of truth for the API
Read the backend's OpenAPI file (openapi.yaml) and use the real paths, field names, and enums from it. Define TypeScript interfaces that mirror the OpenAPI schemas. If the OpenAPI file conflicts with the summary below, the OpenAPI file wins. Summary of intended endpoints:
- reservations: GET /reservations (optional ?status=), GET /reservations/{stylistId}, POST /reservations (requires an `Idempotency-Key` header), POST /reservations/{reservationId}/confirm, PUT /reservations/{reservationId}, DELETE /reservations/{reservationId}
- services: GET /services, GET /services/{stylistId}, POST /services, PUT /services/{serviceId}, PUT /services/{stylistId}/list, DELETE /services/{serviceId}
- feedback: GET /feedback, GET /feedback/{stylistId}, POST /feedback, PUT /feedback/{feedbackId}, DELETE /feedback/{feedbackId}
- media: GET /media, GET /media/{stylistId}, POST /media, PUT /media/{mediaId}, DELETE /media/{mediaId}
- users: GET /users, GET /users/{userId}, POST /users/signup, POST /users/login (returns a JWT)

## Data the backend seed script creates (for your reference only, do not hardcode)
- Salon: "BookBeau Demo Salon", timezone America/New_York
- Accounts (password for all: DemoPass123!):
  - owner@demo.bookbeau.example.com, Olivia Bennett, owner
  - ava@demo.bookbeau.example.com, Ava Morgan, stylist
  - mia@demo.bookbeau.example.com, Mia Chen, stylist
- Services: Signature haircut, Balayage color, Blowout, Classic manicure, Event styling (with descriptions, durations, prices)
- Each stylist offers a subset of the services
- Working hours Monday to Friday, 9:00 to 17:00 for every account
- 5 feedback entries (2 salon-wide, 2 for Ava, 1 for Mia)
- 4 media posts (1 salon-wide, 2 for Ava, 1 for Mia), Unsplash image URLs
- 4 confirmed reservations over the coming days

Use this only to know what a correctly populated screen looks like. Every screen must still be driven by API responses.

## Architecture (Angular)
- Use HttpClient only inside services under src/app/core/api/. No HttpClient calls inside components.
  - One `ApiService` (or one small service per resource: reservations, services, feedback, media, users) that returns typed Observables. Services only call the endpoint and return the response. No transformation beyond typing.
- An HTTP interceptor (functional `HttpInterceptorFn` if the project uses standalone/provideHttpClient, otherwise class-based) that:
  - prepends nothing but attaches `Authorization: Bearer <token>` when a token exists
  - if the debug flag "tamper next token" is set, modifies the token for exactly one request (e.g. alter the last characters of the signature) and then clears the flag
  - records the last request/response (method, URL, status, correlation-ID header such as X-Correlation-ID or X-Request-ID, raw body) into the DebugService
  - never retries and never swallows errors
- An `AuthService` that stores the JWT (in memory and sessionStorage), exposes the logged-in user as returned by the API (name, role) via a signal or BehaviorSubject, and provides login/logout/clear-token. It must not decode the JWT to make permission decisions. If you show the user's name and role, take them from the API response (e.g. login response or GET /users/{userId}), not from decoding the token.
- An `IdempotencyService` or helper: generates `crypto.randomUUID()` for the Idempotency-Key header on POST /reservations. This is a transport concern, not business logic. The booking component generates one key per form submission, keeps it so "Submit again with the same Idempotency-Key" resends it, and "Submit with a new key" generates a new one.
- A `DebugService` holding the last request/response for the debug panel.
- An `ErrorBanner` component (or shared component) that displays HttpErrorResponse status, message/detail from the body, and correlation ID, exactly as the backend returned them.
- Routing via Angular Router with lazy-loaded routes if the project already uses them. Do not add route guards that decide permissions. A simple "is a token present" check for showing the staff dashboard link is acceptable, but the dashboard controls themselves are always shown to a logged-in user and the backend returns 403 when not allowed.
- Forms: use Reactive Forms or template-driven forms, whichever the project already uses. Only built-in validators (required, email, min, max).
- Dates: the DatePipe cannot take IANA timezone names, so create a small pure pipe `salonDate` that formats an ISO string with `Intl.DateTimeFormat` using the timezone provided by the API (or leaves the original string if none is provided). Display only, no date arithmetic. For datetime-local inputs, send the value as the backend's OpenAPI schema requires; do not compute end times or offsets beyond what the form needs to send.

## Pages / routes
1. Home (public): salon name and media gallery (GET /media) with captions, plus the feedback list (GET /feedback) as it comes back.
2. Services (public): list from GET /services. Selecting a stylist (from GET /users) loads GET /services/{stylistId}.
3. Stylists (public): list from GET /users. Each stylist card links to their services, media (GET /media/{stylistId}), feedback (GET /feedback/{stylistId}), and reservations (GET /reservations/{stylistId}).
4. Book an appointment (public): form with stylist (dropdown from API), service (dropdown from API), customer name, contact type (email or phone), contact value, and start date/time. Submit calls POST /reservations. Display the full response, including the returned status. Then show a confirmation step with a field for the verification code and a button calling POST /reservations/{id}/confirm. Do not check slot availability in the UI. Let the backend reject conflicts and display its response. Include the "Submit again with the same Idempotency-Key" and "Submit with a new key" buttons.
5. Leave feedback (public): form (optional stylist, author name, rating, comment) calling POST /feedback.
6. Staff login: email and password calling POST /users/login. Show the logged-in user's name and role as returned by the API, plus a logout button.
7. Staff dashboard (visible after login):
   - Reservations: table from GET /reservations with a status filter dropdown that sends ?status= to the server. Row actions: edit (PUT) and delete (DELETE).
   - Services: manage the catalog (POST, PUT, DELETE) and a stylist's selected list (PUT /services/{stylistId}/list).
   - Media: create, edit, delete posts.
   - Feedback: edit and delete entries.
   Always show these controls to any logged-in user and let the backend return 403 when not allowed, so authorization is visible in demos.
8. Debug panel (collapsible component placed in the root app component, visible on every page): last request method and URL, status code, correlation ID, raw JSON response. Buttons: "Tamper token" (sets the flag so the interceptor modifies the token for the next request only) and "Clear token" (removes the token to show 401 on protected calls).

## Race demo page
Add a "Race demo" route with a form (stylist, service, start time) and a "Fire N simultaneous bookings" button (N configurable, default 5). Send N POST /reservations calls in parallel using `forkJoin`, each with its own Idempotency-Key, with a per-request `catchError` that converts the error into a result object so that one failure does not cancel the others. List each result's status and body in a table. Do NOT interpret the results (no "winner/loser" labels, no counts of successes). Just display what the backend returned.

## Quality
- Show loading and error states for every call.
- Use `async` pipe, signals, or `takeUntilDestroyed`, whichever fits the project, so there are no leaked subscriptions.
- Keep components small; no business logic in components or services.
- Unit tests are optional; if you add any, limit them to the interceptor (adds the header, tamper flag applies once) and the idempotency-key behavior.

## Output
Give me the file tree (new and modified files only) first, then each file's contents, then a "Backend gaps" list (missing endpoints such as availability or working hours, CORS issues, response fields the UI needed but the API did not provide).
