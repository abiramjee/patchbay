# Testing
```bash
.venv/bin/ruff check backend scripts
.venv/bin/pytest -q
.venv/bin/python scripts/evaluate_search.py --check
.venv/bin/python scripts/benchmark.py
cd frontend && npm test && npm run build && npm run e2e
```
**Last local run, 2026-12-07:** ruff clean; 22 backend tests passed; 5 frontend unit tests passed;
2 browser tests passed (full user flow with axe accessibility checks, and a 375 px layout check);
retrieval check passed.
GitHub Actions on commit e69171f: test and container smoke-test jobs passed.

Covers unit, API, database, authentication, security, error handling and retrieval evaluation.
Not covered: PostgreSQL, load testing, a real language model, browsers other than Chromium.
Accessibility checks are automated only.
