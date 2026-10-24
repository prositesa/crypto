"""Pure helpers for the cache-only H4 harness; importing this starts no work."""

from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "h4-composite-pack-v1"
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


def validate_pack(pack: dict, manifest: dict, manifest_sha: str) -> list[dict]:
    if pack.get("schema") != SCHEMA or not IDENT.fullmatch(pack.get("pack_id", "")):
        raise ValueError("Wrong pack schema or ID")
    expected = (manifest["head"], manifest_sha, manifest["archive_sha256"])
    actual = tuple(pack.get(key) for key in ("source_head", "source_manifest_sha256", "source_archive_sha256"))
    if actual != expected:
        raise ValueError("Pack does not bind the exact source/manifest/archive")
    rows = pack.get("mutations")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Pack has no mutation rows")
    ids = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Mutation rows must be objects")
        ident, status = row.get("id", ""), row.get("status")
        if not IDENT.fullmatch(ident) or ident in ids or status not in STATUSES:
            raise ValueError("Duplicate/invalid mutation ID or disposition")
        ids.add(ident)
        for field in ("description", "requirement", "disposition"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"{ident}: missing explicit {field}")
        origin = row.get("origin", {})
        if not isinstance(origin, dict) or any(not isinstance(origin.get(field), str) or not origin[field].strip() for field in ("task", "id", "catalogue")):
            raise ValueError(f"{ident}: missing historical/new-candidate provenance")
        if not isinstance(origin.get("sha256"), str) or not HEX.fullmatch(origin["sha256"]) or type(origin.get("row_index")) is not int or origin["row_index"] < 0:
            raise ValueError(f"{ident}: invalid provenance pin/row")
        if status != "READY":
            continue
        if "recheck_restored" in row and type(row["recheck_restored"]) is not bool:
            raise ValueError(f"{ident}: restored recheck must be an exact boolean")
        if any(field in row for field in ("path", "base_sha256", "application", "target_kind")):
            raise ValueError(f"{ident}: legacy single-target fields are forbidden")
        targets = row.get("targets")
        if not isinstance(targets, list) or len(targets) != 2 or not all(isinstance(target, dict) for target in targets):
            raise ValueError(f"{ident}: exactly two explicit targets required")
        names = [relative(target["path"]).as_posix() for target in targets]
        if names != sorted(set(names)) or len(set(names)) != 2:
            raise ValueError(f"{ident}: two distinct targets must be sorted by path")
        if not isinstance(row.get("complete_payload_sha256"), str) or not HEX.fullmatch(row["complete_payload_sha256"]):
            raise ValueError(f"{ident}: exact aggregate payload identity required")
        for target in targets:
            name = relative(target["path"]).as_posix()
            if manifest["files"].get(name) != target.get("base_sha256"):
                raise ValueError(f"{ident}: wrong target source pin: {name}")
            application = target.get("application", {})
            if application.get("kind") != "scoped_replace" or type(application.get("expected_matches")) is not int or application["expected_matches"] != 1:
                raise ValueError(f"{ident}: unsupported per-target application")
            if not isinstance(application.get("old"), str) or not application["old"] or not isinstance(application.get("new"), str):
                raise ValueError(f"{ident}: missing exact per-target edit")
            if "scope" not in application or (application["scope"] is not None and (not isinstance(application["scope"], str) or not application["scope"].strip())):
                raise ValueError(f"{ident}: invalid per-target AST scope")
            if target.get("target_kind") != "python_module" or not name.endswith(".py"):
                raise ValueError(f"{ident}: both targets must be native imported Python modules")
            module_name(name)
            if not isinstance(target.get("candidate_mutant_sha256"), str) or not HEX.fullmatch(target["candidate_mutant_sha256"]):
                raise ValueError(f"{ident}: both complete changed-file pins required")
        for field in ("tests", "primary_nodes"):
            targets = row.get(field)
            if not isinstance(targets, list) or not targets or not all(isinstance(t, str) for t in targets):
                raise ValueError(f"{ident}: missing {field}")
            if len(set(targets)) != len(targets):
                raise ValueError(f"{ident}: duplicate {field}")
            for target in targets:
                file = relative(target.split("::", 1)[0]).as_posix()
                if not file.startswith("tests/") or file not in manifest["files"]:
                    raise ValueError(f"{ident}: non-frozen test selector")
                if field == "primary_nodes" and "::" not in target:
                    raise ValueError(f"{ident}: primary must name an actual test function")
        oracle = row.get("expected_assertion")
        if not isinstance(oracle, dict) or "any_message_contains" not in oracle:
            raise ValueError(f"{ident}: explicit primary assertion policy required (empty markers are allowed)")
        markers = oracle["any_message_contains"]
        if not isinstance(markers, list) or not all(isinstance(m, str) and m for m in markers):
            raise ValueError(f"{ident}: invalid primary assertion markers")
    return rows


def label_for(ident: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", ident)[:64] + "-" + sha(ident.encode())[:12]


def complete_identity(targets: list[dict]) -> str:
    """Identity of the complete sorted two-file payload, never either half alone."""
    if len(targets) != 2 or len({target["path"] for target in targets}) != 2:
        raise ValueError("Exactly two distinct target identities required")
    rows = sorted(({key: target[key] for key in ("path", "base_sha256", "mutant_sha256")} for target in targets), key=lambda target: target["path"])
    return sha(encoded(rows))
