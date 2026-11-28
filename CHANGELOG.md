# Changelog

## Unreleased
- Login / sign-up page with password accounts (`gateway/users.py`, `/api/v1/auth/register`, `/api/v1/auth/login`); app hidden until signed in; log-out button.


## [1.2.0] - 2026-11
### Added
- **Database per service:** Home Affairs, Police and Commerce each own a separate SQLite database (`HOME_AFFAIRS_DB`,
  `POLICE_DB`, `COMMERCE_DB`); data survives restarts. `python run_all.py --reset` re-seeds the demo data.
- **One container per institution:** `docker-compose.yml` runs the three ministries and the gateway as separate
  containers; the ministries sit on an internal network with no published ports.
- **Production server and TLS:** gunicorn via `docker-entrypoint.sh`; HTTPS between gateway and ministries
  (`SERVICE_CA_BUNDLE`), HTTPS and HSTS at the gateway; `scripts/setup.sh` generates certificate and secrets.
- **JWT login:** `POST /api/v1/auth/token` exchanges an API key for a short-lived HS256 bearer token
  (pinned algorithm, mandatory exp/iat/sub/role, role allow-list). API keys still work.
- **Per-ministry service keys** (`HOME_AFFAIRS_SERVICE_KEY`, `POLICE_SERVICE_KEY`, `COMMERCE_SERVICE_KEY`).
- **Maintenance endpoints via the gateway** (issue/revoke permit, register/close police case, record violation) with
  RBAC, validation, audit entries and cache invalidation. Police cases can now be closed (upsert by case number).
- **Web client:** JWT sign-in, live health, bulk check, maintenance forms, paged/filtered audit trail; no inline
  scripts, so a strict Content-Security-Policy is enforced. Security headers on every response.
- Postman collection and OpenAPI updated (token, bulk, maintenance, audit paging).
- Coverage measured in CI (`--fail-under=90`; currently 97% statements + branches), bandit clean.

### Fixed
- **Thread-pool deadlock** in company checks: orchestration and upstream calls now use separate layered pools
  (regression test: 32 concurrent requests hung on the old design, finish in 0.5 s on the new one).
- Test order no longer matters: each server set owns its own database (no shared module-level state).
- Writes are never retried by the circuit-breaker client (a retry could apply a change twice).

## [1.1.0] - 2026-11
### Added
- Rate limiting (429) per API key; short TTL cache for upstream lookups.
- Request IDs propagated gateway -> services and stored in the audit log.
- Audit of denied attempts (401/403); paginated, filterable audit endpoint.
- Input validation for identifiers (400 on bad input).
- OpenAPI 3 specification at `/api/v1/openapi.json`.
- Dockerfile, docker-compose, `.env.example`.
- GitHub Actions CI with bandit and pip-audit.
- Rules-engine unit tests and 40+ new integration tests (62 total).

### Changed
- API keys and service key now configurable through environment variables.

## [1.0.0] - 2026-10
- Initial submission: three ministry services, gateway, rules engine, web client, 19 tests.
