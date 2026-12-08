# 1. One service, SQLite by default
Accepted. No Redis, task queue or vector database yet: at the current limits indexing takes seconds and
vectors fit in memory. `DATABASE_URL` allows PostgreSQL later (untested). Cost: long requests and
single-process rate limiting.
