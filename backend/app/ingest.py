"""Safe ingestion of untrusted repository archives. Nothing here ever executes repository code."""

import io
import zipfile
from pathlib import PurePosixPath

MAX_ARCHIVE_BYTES = 20 * 1024 * 1024
MAX_FILES = 2000
MAX_FILE_BYTES = 400 * 1024
MAX_TOTAL_BYTES = 30 * 1024 * 1024

LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript",
    ".cjs": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".java": "Java",
    ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".c": "C", ".h": "C", ".cpp": "C++",
    ".cs": "C#", ".php": "PHP", ".swift": "Swift", ".kt": "Kotlin", ".sql": "SQL",
    ".sh": "Shell", ".html": "HTML", ".css": "CSS", ".md": "Markdown", ".json": "JSON",
    ".yml": "YAML", ".yaml": "YAML", ".toml": "TOML",
}
SKIP_DIRS = {"node_modules", ".git", "dist", "build", "vendor", "__pycache__", ".venv", "venv"}
SECRET_NAMES = {".env", "id_rsa", "id_ed25519", "credentials.json", ".npmrc", ".pypirc"}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}


class IngestError(ValueError):
    pass


def detect_language(path: str) -> str | None:
    return LANGUAGES.get(PurePosixPath(path).suffix.lower())


def _skip(path: PurePosixPath) -> bool:
    name = path.name.lower()
    return (
        any(part in SKIP_DIRS for part in path.parts[:-1])
        or name in SECRET_NAMES
        or name.startswith(".env.")
        or path.suffix.lower() in SECRET_SUFFIXES
        or name.endswith((".min.js", "package-lock.json", "pnpm-lock.yaml"))
    )


def read_archive(data: bytes) -> dict[str, str]:
    """Return {relative_path: text} from a zip, entirely in memory (nothing is extracted to disk)."""
    if len(data) > MAX_ARCHIVE_BYTES:
        raise IngestError("Archive is larger than 20 MB")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise IngestError("Not a valid zip archive") from exc

    files: dict[str, str] = {}
    total = 0
    for info in archive.infolist():
        path = PurePosixPath(info.filename)
        if info.is_dir() or path.is_absolute() or ".." in path.parts:
            continue
        if _skip(path) or detect_language(info.filename) is None:
            continue
        if info.file_size > MAX_FILE_BYTES or info.flag_bits & 0x1:  # too big or encrypted
            continue
        # Read with a hard cap: the declared size in a zip header cannot be trusted.
        try:
            with archive.open(info) as handle:
                raw = handle.read(MAX_FILE_BYTES + 1)
        except Exception as exc:  # corrupt member, unsupported compression
            raise IngestError(f"Could not read {info.filename}") from exc
        if len(raw) > MAX_FILE_BYTES or b"\x00" in raw:
            continue
        total += len(raw)
        if total > MAX_TOTAL_BYTES or len(files) >= MAX_FILES:
            raise IngestError("Repository exceeds the indexing limit")
        files[str(path)] = raw.decode("utf-8", errors="replace")

    if not files:
        raise IngestError("No supported source files found")
    # GitHub zips wrap everything in one top-level folder; strip it.
    tops = {p.split("/", 1)[0] for p in files}
    if len(tops) == 1 and all("/" in p for p in files):
        files = {p.split("/", 1)[1]: t for p, t in files.items()}
    return files
