"""Time indexing and querying on a repository at the chunk limit (synthetic source)."""

import json
import random
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.analyze import analyze  # noqa: E402
from app.search import SearchIndex  # noqa: E402

random.seed(0)
words = [f"w{i}" for i in range(8000)]
files = {f"m{i}.py": "\n".join(
    f"def {random.choice(words)}_{n}(): return '{' '.join(random.choices(words, k=6))}'"
    for n in range(600)) for i in range(250)}
t0 = time.perf_counter()
chunks = analyze(files)["chunks"]
t1 = time.perf_counter()
index = SearchIndex(chunks)
t2 = time.perf_counter()
for _ in range(20):
    index.search(" ".join(random.choices(words, k=4)))
t3 = time.perf_counter()
print(json.dumps({"files": len(files), "chunks": len(chunks), "analyze_s": round(t1 - t0, 2),
                  "index_build_s": round(t2 - t1, 2), "query_ms": round((t3 - t2) * 50, 1),
                  "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}))
