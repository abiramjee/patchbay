# Architecture
One FastAPI process serves the API and the built web app (same origin, so no CORS).

**Index flow:** zip upload → `ingest.read_archive` (in memory, limits, secret and dependency files
skipped) → `analyze.analyze` (symbols, import edges, 40-line overlapping chunks) → one JSON document per
project in the database.

**Query flow:** `SearchIndex` is built lazily and cached (4 projects). BM25 and LSA rankings are combined
by reciprocal rank fusion. `answer.answer` returns citations, plus model text if configured.

**Data:** users, sessions (hashed tokens), projects, events (audit and latency/token records).

Decisions are recorded in `docs/adr/`.
