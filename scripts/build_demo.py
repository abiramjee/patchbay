"""Snapshot this repository's own source into frontend/public/demo.json for the static demo."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.analyze import analyze  # noqa: E402
from app.ingest import detect_language  # noqa: E402

# Only git-tracked source goes in, so local secrets and scratch files cannot leak into the demo.
tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
files = {p: (ROOT / p).read_text() for p in tracked
         if p.startswith(("backend/", "frontend/src/", "scripts/")) and detect_language(p)}
data = analyze(files)
project = {"id": 0, "name": "patchbay (this project)", "files": len(data["files"]),
           "symbols": len(data["symbols"]), "edges": len(data["edges"]), "languages": data["languages"],
           "file_list": data["files"], "symbol_list": data["symbols"], "edge_list": data["edges"]}
out = ROOT / "frontend/public/demo.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps({"project": project, "chunks": data["chunks"]}))
print(f"{out.relative_to(ROOT)}: {len(files)} files, {len(data['edges'])} edges")
