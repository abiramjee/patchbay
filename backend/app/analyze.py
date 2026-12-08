"""Syntax-tree analysis: symbols, imports, resolved dependency edges and searchable chunks."""

import ast
import posixpath
from dataclasses import asdict, dataclass

import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Parser

from .ingest import detect_language

CHUNK_LINES = 40


@dataclass
class Symbol:
    path: str
    name: str
    kind: str
    start: int
    end: int


@dataclass
class Chunk:
    path: str
    start: int
    end: int
    symbol: str
    text: str


def _python(path: str, source: str) -> tuple[list[Symbol], list[str]]:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return [], []
    symbols: list[Symbol] = []
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            symbols.append(Symbol(path, node.name, kind, node.lineno, node.end_lineno or node.lineno))
        elif isinstance(node, ast.Import):
            imports += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            imports.append(base)
            joiner = "" if base.endswith(".") else "."
            imports += [f"{base}{joiner}{alias.name}" for alias in node.names]
    return symbols, imports


_GRAMMARS = {
    ".ts": Language(tree_sitter_typescript.language_typescript()),
    ".tsx": Language(tree_sitter_typescript.language_tsx()),
}
_JS = Language(tree_sitter_javascript.language())
_KINDS = {
    "function_declaration": "function", "generator_function_declaration": "function",
    "class_declaration": "class", "method_definition": "method",
    "interface_declaration": "interface", "type_alias_declaration": "type",
}


def _javascript(path: str, source: str) -> tuple[list[Symbol], list[str]]:
    parser = Parser(_GRAMMARS.get(posixpath.splitext(path)[1], _JS))
    symbols: list[Symbol] = []
    imports: list[str] = []
    stack = [parser.parse(source.encode()).root_node]
    while stack:  # iterative walk: hostile input cannot blow the recursion limit
        node = stack.pop()
        stack.extend(node.children)
        name = None
        kind = _KINDS.get(node.type)
        if kind:
            name = node.child_by_field_name("name")
        elif node.type == "variable_declarator":
            value = node.child_by_field_name("value")
            if value is not None and value.type in ("arrow_function", "function_expression"):
                name, kind = node.child_by_field_name("name"), "function"
        if name is not None and kind:
            symbols.append(Symbol(path, name.text.decode(errors="replace"), kind,
                                  node.start_point[0] + 1, node.end_point[0] + 1))
        if node.type in ("import_statement", "export_statement"):
            target = node.child_by_field_name("source")
            if target is not None:
                imports.append(target.text.decode(errors="replace").strip("'\"`"))
    return symbols, imports


def _resolve(path: str, spec: str, language: str, known: set[str]) -> str | None:
    folder = posixpath.dirname(path)
    if language == "Python":
        level = len(spec) - len(spec.lstrip("."))
        tail = spec.lstrip(".").replace(".", "/")
        if level:
            base = folder
            for _ in range(level - 1):
                base = posixpath.dirname(base)
            roots = [base]
        else:  # absolute import: try every ancestor folder as a source root
            roots = [folder]
            while roots[-1]:
                roots.append(posixpath.dirname(roots[-1]))
        for root in roots:
            stem = posixpath.join(root, tail) if tail else root
            for candidate in (f"{stem}.py", posixpath.join(stem, "__init__.py")):
                if candidate in known and candidate != path:
                    return candidate
        return None
    if not spec.startswith("."):
        return None  # third-party package
    stem = posixpath.normpath(posixpath.join(folder, spec))
    suffixes = ["", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js"]
    return next((stem + s for s in suffixes if stem + s in known), None)


def _chunks(path: str, source: str, symbols: list[Symbol]) -> list[Chunk]:
    """Fixed windows with overlap, each labelled with the narrowest enclosing symbol."""
    lines = source.splitlines()
    chunks = []
    step = CHUNK_LINES - 10
    for offset in range(0, max(len(lines), 1), step):
        window = lines[offset : offset + CHUNK_LINES]
        if not "".join(window).strip():
            continue
        start, end = offset + 1, offset + len(window)
        inside = [s for s in symbols if s.start <= end and s.end >= start]
        names = " ".join(dict.fromkeys(s.name for s in sorted(inside, key=lambda s: s.start)))
        chunks.append(Chunk(path, start, end, names, "\n".join(window)))
        if end >= len(lines):
            break
    return chunks


def analyze(files: dict[str, str]) -> dict:
    known = set(files)
    symbols: list[Symbol] = []
    chunks: list[Chunk] = []
    edges: set[tuple[str, str]] = set()
    nodes = []
    languages: dict[str, int] = {}
    for path, source in sorted(files.items()):
        language = detect_language(path) or "Other"
        found: list[Symbol] = []
        imports: list[str] = []
        if language == "Python":
            found, imports = _python(path, source)
        elif language in ("JavaScript", "TypeScript"):
            found, imports = _javascript(path, source)
        for spec in imports:
            target = _resolve(path, spec, language, known)
            if target:
                edges.add((path, target))
        line_count = len(source.splitlines())
        languages[language] = languages.get(language, 0) + line_count
        nodes.append({"path": path, "language": language, "lines": line_count, "symbols": len(found)})
        symbols += found
        chunks += _chunks(path, source, found)
    return {
        "files": nodes,
        "symbols": [asdict(s) for s in sorted(symbols, key=lambda s: (s.path, s.start))],
        "edges": [{"source": a, "target": b} for a, b in sorted(edges)],
        "languages": dict(sorted(languages.items(), key=lambda kv: -kv[1])),
        "chunks": [asdict(c) for c in chunks],
    }
