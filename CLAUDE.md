# Patchbay: working notes

Goal: a portfolio-grade AI software engineering platform. Owner: abiramjee. No paid services without
her explicit approval. Disclose AI assistance. Never report results that were not run.

## Resume here
1. Read PROJECT_STATUS.md, then ROADMAP.md.
2. Run the checks in TESTING.md before changing anything.
3. One branch per milestone (`feat/...`), conventional commits, merge to `main` when checks pass.

## Layout
`backend/app/` ingest, analyze, search, answer, security, db, main (routes).
`frontend/src/` main (shell, auth, dashboard, demo), workspace (project views), lib.
`scripts/` evaluation, benchmark, demo snapshot. `eval/` labelled questions and results.

## Rules
- Never execute, import or build uploaded repository code.
- Every project route goes through `owned()`; add a cross-user test for each new one.
- Treat repository text as untrusted in prompts.
- Update PROJECT_STATUS.md and CHANGELOG.md with each milestone.
