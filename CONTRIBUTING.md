# Contributing / Team workflow

Two-person team. `main` is always demo-ready and protected: no direct pushes.

## Branching
- `feature/<short-name>` for new work, `fix/<short-name>` for bug fixes, `docs/<short-name>` for documentation.
- One change per branch; open a pull request into `main`.

## Pull requests
- Every PR is reviewed by the *other* team member before merge.
- CI must be green (tests + bandit + pip-audit).
- Describe what changed, why, and how it was tested.

## Commit messages
Imperative mood, one line summary, e.g. `Add rate limiting to gateway`, `Fix cache not storing 404s`.

## Security rules
- Never commit real keys. Use environment variables (see `.env.example`).
- Keep dependencies updated; resolve `pip-audit` findings before merging.
- Report suspected vulnerabilities to the team lead privately, not in a public issue.

## Ownership
- Member 1: ministry services (`services/`), data seed, service tests.
- Member 2: gateway, rules engine, web client, CI (`gateway/`, `.github/`).

## Running things
- Tests with coverage: `coverage run -m unittest discover -s tests -t . && coverage report`
- Demo (one process): `python run_all.py` -> http://127.0.0.1:5000 (`--reset` re-seeds the databases)
- Separate containers + TLS: `./scripts/setup.sh && docker compose up --build` -> https://localhost:5000
