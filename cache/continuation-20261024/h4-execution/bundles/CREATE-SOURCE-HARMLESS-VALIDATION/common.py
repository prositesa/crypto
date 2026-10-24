"""Pure helpers for the cache-only H4 harness; importing this starts no work."""

from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "h4-create-source-pack-v1"
STATUSES = {"READY", "BLOCKED", "SUPERSEDED", "EQUIVALENT"}
FILES = ("common.py", "host.py", "inner.py", "fresh_pytest.py")
HEX = re.compile(r"[0-9a-f]{64}\Z")
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def encoded(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")


def save(path: Path, value: Any, *, exclusive: bool = False) -> None:
    with path.open("xb" if exclusive else "wb") as handle:
        handle.write(encoded(value))
        handle.flush()


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


def relative(value: str) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError(f"Not a canonical relative path: {value!r}")
    path = Path(value)
    if path.is_absolute() or ":" in value or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError(f"Unsafe relative path: {value!r}")
    return path


def inside(root: Path, value: str) -> Path:
    path = root / relative(value)
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError(f"Path escapes its private root: {value}")
    return path


def check_manifest(root: Path, manifest: dict) -> dict[str, str]:
    files = manifest.get("files")
    if not isinstance(files, dict) or not files or not isinstance(manifest.get("head"), str) or not re.fullmatch(r"[0-9a-f]{40}", manifest["head"]):
        raise ValueError("Missing immutable source manifest")
    if not isinstance(manifest.get("archive_sha256"), str) or not HEX.fullmatch(manifest["archive_sha256"]):
        raise ValueError("Missing external source archive pin")
    for name, expected in files.items():
        path = inside(root, name)
        if not isinstance(expected, str) or not HEX.fullmatch(expected) or not path.is_file() or sha(path.read_bytes()) != expected:
            raise ValueError(f"Source pin differs or is missing: {name}")
    return files


def inventory(root: Path, pruned: set[str] | frozenset[str]) -> dict[str, str]:
    result = {}

    def fail(error: OSError) -> None:
        raise error

    for directory, folders, files in root.walk(top_down=True, on_error=fail):
        folders[:] = sorted(set(folders) - set(pruned))
        for name in sorted(files):
            path = directory / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Unexpected private linked/nonregular file: {rel}")
            inside(root, rel)
            result[rel] = sha(path.read_bytes())
    return result


def bytecode(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*") if path.is_file() and path.suffix in {".pyc", ".pyo"})


def clean_private_bytecode(root: Path) -> list[str]:
    # Called only by the Linux driver on its private /work, never on mounted /src.
    if root.resolve() != Path("/work"):
        raise ValueError("Bytecode cleanup is restricted to the private /work")
    removed = []
    for path in bytecode(root):
        rel = path.relative_to(root).as_posix()
        inside(root, rel).unlink()
        removed.append(rel)
    return removed


def _scopes(node: ast.AST, prefix: str = ""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = f"{prefix}.{child.name}" if prefix else child.name
            yield name, child
        yield from _scopes(child, name)


def changed_bytes(original: bytes, row: dict) -> bytes:
    application = row["application"]
    old, new = application["old"], application["new"]
    text = original.decode("utf-8")
    first, end = 0, len(text)
    scope = application.get("scope")
    if scope is not None:
        found = [node for name, node in _scopes(ast.parse(text)) if name == scope]
        if len(found) != 1:
            raise ValueError(f"{row['id']}: scope does not resolve uniquely: {scope}")
        node = found[0]
        lines = text.splitlines(keepends=True)
        decorators = getattr(node, "decorator_list", ())
        start_line = min([node.lineno, *(item.lineno for item in decorators)])
        first = sum(map(len, lines[:start_line - 1]))
        end = sum(map(len, lines[:node.end_lineno]))
    piece = text[first:end]
    if piece.count(old) != 1:
        raise ValueError(f"{row['id']}: exact anchor occurs {piece.count(old)} times in scope")
    result = (text[:first] + piece.replace(old, new, 1) + text[end:]).encode("utf-8")
    if result == original:
        raise ValueError(f"{row['id']}: no-op mutation")
    return result


def node_matches(actual: str, expected: str) -> bool:
    return actual == expected or actual.startswith(expected + "[")


def module_name(path: str) -> str:
    parts = list(relative(path).with_suffix("").parts)
    if parts and parts[0] == "src":
        parts.pop(0)
    if parts and parts[-1] == "__init__":
        parts.pop()
    if not parts or not all(part.isidentifier() for part in parts):
        raise ValueError(f"Not an importable Python module path: {path}")
    return ".".join(parts)



CREATE_PATH = "src/trader_domain/scratch_mv0.py"
SCANNER_PATH = "tests/architecture/test_venue_static.py"
SCANNER_TEST = SCANNER_PATH + "::test_every_binary_branch_over_the_segments_is_listed_and_guarded"


def create_bytes(row: dict) -> bytes:
    application = row["application"]
    candidate = application["new"].encode("utf-8")
    if sha(candidate) != row["candidate_mutant_sha256"]:
        raise ValueError("Sealed new-source candidate hash differs")
    # No syntax-error acceptance and no execution/import of this source-text candidate.
    compile(candidate, CREATE_PATH, "exec", dont_inherit=True)
    return candidate


def validate_pack(pack: dict, manifest: dict, manifest_sha: str) -> list[dict]:
    if pack.get("schema") != SCHEMA or not IDENT.fullmatch(pack.get("pack_id", "")):
        raise ValueError("Wrong narrow create-source pack schema or ID")
    expected = (manifest["head"], manifest_sha, manifest["archive_sha256"])
    actual = tuple(pack.get(key) for key in ("source_head", "source_manifest_sha256", "source_archive_sha256"))
    if actual != expected or len(manifest["files"]) != 1257:
        raise ValueError("Create pack does not bind the exact CEF 1257-file source")
    if CREATE_PATH in manifest["files"]:
        raise ValueError("Declared scratch source must be absent in the immutable baseline")
    rows = pack.get("mutations")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Create pack has no rows")
    ids = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Mutation row must be an object")
        ident, status = row.get("id", ""), row.get("status")
        if not IDENT.fullmatch(ident) or ident in ids or status not in STATUSES:
            raise ValueError("Duplicate/invalid mutation ID or disposition")
        ids.add(ident)
        for field in ("description", "requirement", "disposition"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"{ident}: missing explicit {field}")
        origin = row.get("origin", {})
        if not isinstance(origin, dict) or any(not isinstance(origin.get(field), str) or not origin[field].strip() for field in ("task", "id", "catalogue")):
            raise ValueError(f"{ident}: missing provenance")
        if not isinstance(origin.get("sha256"), str) or not HEX.fullmatch(origin["sha256"]) or type(origin.get("row_index")) is not int or origin["row_index"] < 0:
            raise ValueError(f"{ident}: invalid provenance pin/index")
        if status != "READY":
            continue
        if row.get("path") != CREATE_PATH or row.get("target_kind") != "new_source_text" or row.get("base_absent") is not True or row.get("base_sha256") is not None:
            raise ValueError(f"{ident}: only the exact absent scratch new_source_text path is supported")
        guard = row.get("existing_source_guard")
        if guard != {"path": SCANNER_PATH, "sha256": manifest["files"][SCANNER_PATH]}:
            raise ValueError(f"{ident}: wrong existing scanner source pin")
        application = row.get("application", {})
        if set(application) != {"kind", "expected_absent", "new"} or application["kind"] != "create_sealed_source" or application["expected_absent"] is not True or not isinstance(application["new"], str) or not application["new"]:
            raise ValueError(f"{ident}: exact sealed-source creation protocol required")
        if not isinstance(row.get("candidate_mutant_sha256"), str) or not HEX.fullmatch(row["candidate_mutant_sha256"]):
            raise ValueError(f"{ident}: missing candidate source pin")
        if row.get("tests") != [SCANNER_TEST] or row.get("primary_nodes") != [SCANNER_TEST] or row.get("recheck_restored") is not True:
            raise ValueError(f"{ident}: only the original native AST source test with a restored recheck is supported")
        oracle = row.get("expected_assertion")
        if not isinstance(oracle, dict) or set(oracle) != {"any_message_contains"} or not isinstance(oracle["any_message_contains"], list) or not all(isinstance(value, str) and value for value in oracle["any_message_contains"]):
            raise ValueError(f"{ident}: explicit unchanged strict named assertion policy required")
        create_bytes(row)
    return rows


def label_for(ident: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", ident)[:64] + "-" + sha(ident.encode())[:12]
