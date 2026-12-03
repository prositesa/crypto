"""Prepare the ACKed one-file child of the immutable low-v1 Store candidate."""

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-existing-source/CRYPTO")
RELATIVE = "src/trader/store/store.py"
BASE_SHA = "75ab56d548ac3b90fc93d1106842af6dd64c0e22b4f921ee2aaea34f598e4e3b"
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"


def main() -> None:
    original = (STAGE / "candidate" / RELATIVE).read_bytes()
    assert hashlib.sha256(original).hexdigest() == BASE_SHA
    source = original.decode()
    source = source.replace("import sqlite3\n", "import os\nimport sqlite3\n", 1)
    helper = '''def _require_existing_core_metadata(database: DatabaseFile) -> None:
    named = database.path.lstat()
    if (
        named.st_uid != os.geteuid()
        or (named.st_dev, named.st_ino) != database.key
        or database.problems()
    ):
        raise StoreError(StoreRefusal.PATH_INVALID, "existing Core metadata identity changed")


'''
    assert source.count("class Store:\n") == 1
    source = source.replace("class Store:\n", helper + "class Store:\n", 1)
    before = """            with operation.startup_scope():
                operation.pin(database)
                self._require_no_mounted_sqlite_file(database.path)
"""
    after = """            with operation.startup_scope():
                # Metadata only before kernel exclusion: closing any extra Core
                # FD could release another same-process SQLite owner's locks.
                _require_existing_core_metadata(database)
                operation.check()
                self._require_no_mounted_sqlite_file(database.path)
"""
    assert source.count(before) == 1
    source = source.replace(before, after, 1)
    before = """                    failure=operation,
                )
                operation.check()
                operation.verify_file()
"""
    after = """                    failure=operation,
                )
                # The exclusive native sidecar is held before the first Core FD.
                operation.pin(database)
                operation.check()
                operation.verify_file()
"""
    assert source.count(before) == 1
    source = source.replace(before, after, 1)
    result = subprocess.run(
        [RUFF, "format", "--no-cache", "--stdin-filename", RELATIVE, "-"],
        cwd=ROOT, input=source.encode(), capture_output=True, check=True,
    )
    data = result.stdout
    tree = ast.parse(data, filename=RELATIVE)
    compile(tree, RELATIVE, "exec")
    lint = subprocess.run(
        [RUFF, "check", "--no-cache", "--stdin-filename", RELATIVE, "-"],
        cwd=ROOT, input=data, capture_output=True,
    )
    output = STAGE / "ordering-fix" / RELATIVE
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    patch = STAGE / "ordering-fix/store-pin-after-kernel.patch"
    patch.write_text("".join(difflib.unified_diff(
        original.decode().splitlines(keepends=True), data.decode().splitlines(keepends=True),
        fromfile="a/" + RELATIVE, tofile="b/" + RELATIVE,
    )), encoding="utf-8", newline="\n")
    record = {
        "path": RELATIVE, "parent_v1_sha256": BASE_SHA,
        "candidate_path": str(output), "candidate_sha256": hashlib.sha256(data).hexdigest(),
        "patch": str(patch), "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest(),
        "ast": "PASS", "compile": "PASS", "ruff_exit": lint.returncode,
        "ruff_stdout": lint.stdout.decode(), "ruff_stderr": lint.stderr.decode(),
        "scope": "Root ACKed new-path ordering only: metadata UID/identity before sidecar; actual exclusive kernel before first Core pin FD. API unchanged. Frozen low-v1 copies unchanged.",
        "runtime": "UNRUN; Root applies/reviews/runs affected actual-source static checks",
    }
    proof = STAGE / "ordering-fix/sourceproof.json"
    proof.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))
    if lint.returncode:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
