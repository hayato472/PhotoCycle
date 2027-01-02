# Backend Production Readiness

## Health endpoints

### GET /api/health

Lightweight liveness endpoint.

Returns HTTP 200 when the application can respond.

### GET /api/ready

Checks required backend services and local runtime data.

Returns:

- HTTP 200 when required dependencies are available.
- HTTP 503 when required dependencies are unavailable.

Readiness checks cover:

- Building visibility
- Astronomy
- Celestial visibility
- Elevation
- Shooting candidates
- Weather service configuration
- Bike-share service configuration
- DEM
- Shooting search
- Routing data availability

Road networks remain lazily initialized.

The readiness endpoint does not perform external API
requests or verify road network integrity.

## CORS

Allowed frontend origins are configured using:

CORS_ALLOWED_ORIGINS

Multiple origins are separated by commas.

The default configuration allows no cross-origin requests.

Allowed methods:

- GET
- POST

Allowed request headers include:

- Content-Type
- Authorization

Credentialed cross-origin requests are disabled.

CORS is not an authentication or rate-limiting mechanism.

## Validation

- Readiness and CORS tests: 17 passed
- Lifespan, routing and shooting plan tests: 37 passed
- Production-like local readiness: HTTP 200
- Allowed CORS preflight: HTTP 200
- Disallowed CORS preflight: HTTP 400

## Remaining limitations

- Cloud Run startup and liveness probes are not deployed.
- Public API authentication and rate limiting remain pending.
- External API availability is not guaranteed by readiness.
- Starlette TestClient dependency migration remains pending.
