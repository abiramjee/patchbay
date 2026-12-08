# Requirements and acceptance criteria
| Module | Criterion | Met? |
|---|---|---|
| A Repository intelligence | Upload is parsed without execution; traversal and secret files dropped | Yes (tests) |
| A | Python/TS imports resolve to edges and appear on the map | Yes (tests, browser) |
| A | Hybrid Recall@5 ≥ 0.90 on the evaluation set | Yes |
| A | GitHub integration; neural embeddings; generative Q&A evaluated | No |
| B Autonomous engineering | Plan, edit, test and retry a change | No |
| C Secure execution | Validated sandbox, test runs, security scanning | No |
| D Review studio | Editor, diffs, approval, pull requests | No |
| E Model customization | Datasets, LoRA training, comparison, playground | No |
| F Observability | Latency and token records per request | Partial: recorded and exposed by API, no dashboard |
| G Security | Auth, isolation, validation, rate limit, audit, session expiry | Yes (tests) |
