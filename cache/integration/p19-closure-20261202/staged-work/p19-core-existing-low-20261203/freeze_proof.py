"""Freeze only released low sources and separate UNRUN causal-control offer."""

import ast
import difflib
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-existing-source/CRYPTO")
BASE = "2b8f2b10bad05c0a96b9827b72418de1a891bc8e"
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
EXPECTED = {
    "store.py": "75ab56d548ac3b90fc93d1106842af6dd64c0e22b4f921ee2aaea34f598e4e3b",
    "writer_lock.py": "4ede13ef8aba415507fd57193aa1e02012187f3e888153d083538ad22e16a3b4",
    "connection.py": "d9b1ea6836aa93d70c8ae9b4783c9f6bf2e2dbee627d4fb60b24c346ce42520b",
}


def main() -> None:
    pins = []
    patch_parts = []
    for name, expected in EXPECTED.items():
        relative = "src/trader/store/" + name
        path = STAGE / "candidate" / relative
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        assert digest == expected, relative
        tree = ast.parse(data, filename=relative)
        compile(tree, relative, "exec")
        original = subprocess.run(
            ["git", "show", f"{BASE}:{relative}"],
            cwd=ROOT, capture_output=True, check=True,
        ).stdout
        pins.append({
            "path": relative, "candidate_path": str(path), "base_sha256": hashlib.sha256(original).hexdigest(),
            "candidate_sha256": digest, "ast": "PASS", "compile": "PASS",
        })
        patch_parts.append("".join(difflib.unified_diff(
            original.decode().splitlines(keepends=True), data.decode().splitlines(keepends=True),
            fromfile="a/" + relative, tofile="b/" + relative,
        )))
    patch = STAGE / "core-existing-low.patch"
    patch.write_text("".join(patch_parts), encoding="utf-8", newline="\n")

    controls = STAGE / "controls/test_existing_core_open.py"
    target = "tests/unit/store/test_existing_core_open.py"
    formatted = subprocess.run(
        [RUFF, "format", "--no-cache", "--stdin-filename", target, "-"],
        cwd=ROOT, input=controls.read_bytes(), capture_output=True, check=True,
    ).stdout
    controls.write_bytes(formatted)
    tree = ast.parse(formatted, filename=target)
    compile(tree, target, "exec")
    lint = subprocess.run(
        [RUFF, "check", "--no-cache", "--stdin-filename", target, "-"],
        cwd=ROOT, input=formatted, capture_output=True,
    )
    record = {
        "utc": datetime.now(UTC).isoformat(), "base": BASE,
        "release": "Root8006607bf7/P6 candidate-only low3; staged source ONLY, no receiver/Git apply",
        "pins": pins,
        "patch": {"path": str(patch), "sha256": hashlib.sha256(patch.read_bytes()).hexdigest()},
        "source_checks": {
            "ruff": "PASS3 through stdin with actual original package filenames",
            "format": "PASS3 candidate source formatter; frozen SHA unchanged",
            "mypy": "PASS3 strict --follow-imports=silent --no-incremental --cache-dir nul with actual three shadow-files; no stubs/import execution",
            "environmental_attempts": "Two earlier mypy cache mkdir failures before analysis: WinError5. No escalation or outside write; supported os.devnull metadata disable allowed exact source analysis.",
        },
        "controls_offer": {
            "path": str(controls), "proposed_path": target,
            "sha256": hashlib.sha256(formatted).hexdigest(), "ast": "PASS", "compile": "PASS",
            "ruff_exit": lint.returncode, "ruff_stdout": lint.stdout.decode(), "ruff_stderr": lint.stderr.decode(),
            "state": "UNAPPLIED/UNRUN separate new-test proposal, not included in the leased3 source patch",
            "cases": ["actual native SQLite closes BEFORE original pin FD; pin survives both high startup scopes", "same immutable deadline before original COMMIT; ordinary timeout rolls back and physically retires", "empty/unversioned original Core refuses initialization and preserves original bytes/rows"],
        },
        "ownership": "Missing Core resolves before FD/sidecar. Valid Core may create original sidecar. All raw SQLite/pin/lock custody remains until physical retirement; failed close never retries, failed fsync never authorizes mutation. Ordinary constructor/close paths unchanged without new context.",
        "runtime": "UNRUN; no product imports/pytest/Linux/SSH/target probe/sync",
        "selected_store_ordering_child": json.loads((STAGE / "ordering-fix/sourceproof.json").read_text(encoding="utf-8")),
        "review": "Use ACKed ordering-fix Store child a425, NOT immutable v1 Store75ab. Other low2 remain frozen. Ready for SAME integrated review; Root affected/combined static includes the child. No C0 or phase acceptance claimed.",
        "integration": "Root to compose exact low3 + high3 and run original combined source checks; latest high pins are separate owner evidence",
    }
    proof = STAGE / "sourceproof.json"
    proof.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"patch": record["patch"], "proof_sha256": hashlib.sha256(proof.read_bytes()).hexdigest(), "control_ruff": lint.returncode, "control_stdout": lint.stdout.decode(), "control_stderr": lint.stderr.decode()}, indent=2))
    if lint.returncode:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
