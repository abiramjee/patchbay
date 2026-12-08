"""Measure retrieval quality on the installed httpx package against hand-labelled questions.

Usage: python scripts/evaluate_search.py [--check] [--write]
"""

import argparse
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.analyze import analyze  # noqa: E402
from app.search import SearchIndex  # noqa: E402

FLOOR = {"hybrid_recall@5": 0.90}


def corpus() -> dict[str, str]:
    base = Path(httpx.__file__).parent
    return {str(p.relative_to(base)): p.read_text() for p in sorted(base.rglob("*.py"))}


def evaluate() -> dict:
    questions = json.loads((ROOT / "eval/questions.json").read_text())
    index = SearchIndex(analyze(corpus())["chunks"])
    results = {}
    for mode in ("bm25", "vector", "hybrid"):
        ranks = []
        for item in questions:
            hits = index.search(item["q"], limit=50, mode=mode)
            files = list(dict.fromkeys(h["path"] for h in hits))  # file-level ranking
            ranks.append(next((i for i, f in enumerate(files, 1) if f in item["files"]), None))
        total = len(ranks)
        results[mode] = {
            "recall@1": round(sum(r == 1 for r in ranks) / total, 3),
            "recall@5": round(sum(r is not None and r <= 5 for r in ranks) / total, 3),
            "mrr": round(sum(1 / r for r in ranks if r) / total, 3),
        }
    return {"corpus": f"httpx {httpx.__version__}", "files": len(corpus()), "chunks": len(index.chunks),
            "questions": len(questions), "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if below the regression floor")
    parser.add_argument("--write", action="store_true", help="save eval/results.json")
    args = parser.parse_args()
    report = evaluate()
    print(json.dumps(report, indent=2))
    if args.write:
        (ROOT / "eval/results.json").write_text(json.dumps(report, indent=2) + "\n")
    if args.check and report["results"]["hybrid"]["recall@5"] < FLOOR["hybrid_recall@5"]:
        sys.exit("Retrieval quality regressed below the floor")
