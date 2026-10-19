"""Pure shared validation for the ignored R10 mutation execution harness."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess

HASH = re.compile(r"[0-9a-f]{64}\Z")
IDENT = re.compile(r"R10-[A-Z0-9-]+\Z")
READY = "STATIC_READY_NOT_RUN"
EQUIVALENT = "PROVEN_EQUIVALENT_VALID_SCHEMA"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def save(path: Path, value: object, *, exclusive: bool = False) -> None:
    with path.open("xb" if exclusive else "wb") as stream:
        stream.write(json_bytes(value))


def inside(root: Path, relative: str) -> Path:
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or "\\" in relative or not relative:
        raise ValueError("Unsafe snapshot-relative path: " + relative)
    path = root.joinpath(*pure.parts)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Snapshot path escaped root: " + relative)
    return path


def inventory(root: Path) -> dict[str, str]:
    """Every tracked/nonignored pending canonical file; no cache/.git contents."""
    done = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-c", f"safe.directory={root}",
         "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root, capture_output=True, check=False, timeout=60,
    )
    if done.returncode:
        raise ValueError("Cannot enumerate complete canonical Git inventory: " + done.stderr.decode("utf-8", "replace"))
    names = sorted({name.decode("utf-8") for name in done.stdout.split(b"\0") if name})
    result = {}
    for name in names:
        if name.split("/", 1)[0] in {".git", ".cache", ".venv", "_wf"}:
            raise ValueError("Generated/ignored state unexpectedly tracked: " + name)
        path = inside(root, name)
        if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
            raise ValueError("Credential-bearing file cannot enter mutation snapshot: " + name)
        if path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("Missing, linked, submodule or nonregular canonical input: " + name)
        result[name] = sha(path.read_bytes())
    if not result:
        raise ValueError("Empty canonical inventory is never a complete snapshot")
    return result


def validate_catalogue(raw: bytes, digest: str, root: Path) -> dict:
    if not HASH.fullmatch(digest) or sha(raw) != digest:
        raise ValueError("Catalogue bytes do not match explicitly supplied SHA256")
    value = json.loads(raw)
    match = re.fullmatch(r"r10-mutation-design-v([0-9]+)", value.get("schema", ""))
    if match is None or int(match[1]) < 3:
        raise ValueError("Explicit immutable v3-or-newer catalogue required")
    rows = value["mutants"]
    ids = [row["id"] for row in rows]
    if not rows or len(ids) != len(set(ids)) or any(not IDENT.fullmatch(name) for name in ids):
        raise ValueError("Mutation IDs must be nonempty, unique, safe R10 IDs")
    if value["entry_count"] != len(rows):
        raise ValueError("Catalogue count mismatch")
    for path, expected in value["source_and_selected_test_sha256"].items():
        if not HASH.fullmatch(expected) or sha(inside(root, path).read_bytes()) != expected:
            raise ValueError("Catalogue source/test checkpoint no longer matches: " + path)
    for row in rows:
        if row["status"] not in {READY, EQUIVALENT} or row.get("missing_control") is not None:
            raise ValueError("Unresolved/nonexecutable catalogue row: " + row["id"])
        changed = mutated_bytes(inside(root, row["path"]).read_bytes(), row)
        compile(changed, "<mutation-design:" + row["id"] + ">", "exec", dont_inherit=True)
        targets = row["tests"]
        if not targets or len(targets) != len(set(targets)):
            raise ValueError("Empty/duplicate focused selectors: " + row["id"])
        for target in targets:
            path, separator, name = target.partition("::")
            if not separator or not path.startswith("tests/") or not name.isidentifier():
                raise ValueError("Need explicit top-level focused test selector: " + target)
            if not any(isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name
                       for node in ast.parse(inside(root, path).read_bytes()).body):
                raise ValueError("Missing focused selector: " + target)
        if row["status"] == EQUIVALENT and not row.get("equivalence_proof"):
            raise ValueError("Equivalent row lacks a reasoned proof")
    equivalent = {row["id"] for row in rows if row["status"] == EQUIVALENT}
    if not {"R10-SESSION-NS-E", "R10-SESSION-NS-V"} <= equivalent:
        raise ValueError("The two reviewed valid-domain equivalents must retain no-kill status")
    return value


def mutated_bytes(raw: bytes, row: dict) -> bytes:
    if sha(raw) != row["base_source_sha256"] or not row["path"].startswith("src/"):
        raise ValueError("Wrong source checkpoint: " + row["id"])
    source = raw.decode("utf-8")
    found = []

    def visit(body: list[ast.stmt], prefix: str = "") -> None:
        for node in body:
            if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                name = prefix + node.name
                if name == row["scope"]:
                    found.append(node)
                visit(node.body, name + ".")

    visit(ast.parse(source).body)
    if len(found) != 1:
        raise ValueError("Mutation AST scope is not unique: " + row["id"])
    node = found[0]
    lines = source.splitlines(keepends=True)
    block = "".join(lines[node.lineno - 1:node.end_lineno])
    if block != row["old"] or block.count(row["local_old"]) != 1:
        raise ValueError("Exact scoped edit changed: " + row["id"])
    replacement = block.replace(row["local_old"], row["local_new"], 1)
    if replacement != row["new"]:
        raise ValueError("Reviewed scoped replacement differs: " + row["id"])
    changed = ("".join(lines[:node.lineno - 1]) + replacement + "".join(lines[node.end_lineno:])).encode("utf-8")
    if sha(changed) != row["mutant_source_sha256"]:
        raise ValueError("Reviewed mutant SHA differs: " + row["id"])
    return changed


def module_name(path: str) -> str:
    if not path.startswith("src/") or not path.endswith(".py"):
        raise ValueError("Not a production Python module: " + path)
    return path.removeprefix("src/").removesuffix(".py").replace("/", ".")
