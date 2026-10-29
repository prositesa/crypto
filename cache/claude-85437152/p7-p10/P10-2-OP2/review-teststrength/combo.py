"""Apply a GROUP of review mutants at once to a scratch tree and run the rest of the broad set.

usage: python combo.py <worktree> <evidence_dir> <tree_name> <label> <mutant ids...>

The tree (``<evidence>/<tree_name>``) is a copy of the worktree; every touched file is restored
from its pristine bytes and checked against the worktree afterwards. A group that passes here
means none of the group's mutants is killed by these files (a single mutant could in principle
be masked by another; the groups avoid overlapping lines).
"""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REST = [
    "tests/unit/risk/test_r11_context_v2.py",
    "tests/unit/risk/test_determinism.py",
    "tests/unit/risk/test_engine_recheck.py",
    "tests/unit/risk/test_limit_set.py",
    "tests/unit/ctl/test_risk_engine_wiring.py",
    "tests/unit/ctl/test_paper_config_wiring.py",
    "--deselect",
    "tests/unit/risk/test_r11_context_v2.py::test_fresh_child_executes_stored_only_context_with_private_bytecode_and_code_proof",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    worktree, evidence, tree_name, label = (
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        sys.argv[3],
        sys.argv[4],
    )
    ids = sys.argv[5:]
    spec = importlib.util.spec_from_file_location("mr", evidence / "mutate_review.py")
    assert spec is not None and spec.loader is not None
    mr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mr)
    by_id = {m["id"]: m for m in mr.MUTANTS}
    tree = evidence / tree_name
    touched: dict[Path, tuple[bytes, str]] = {}
    try:
        for key in ids:
            for rel, old, new in by_id[key]["edits"]:
                path = tree / rel
                if path not in touched:
                    touched[path] = (path.read_bytes(), sha(path))
                text = path.read_text(encoding="utf-8")
                if text.count(old) != 1:
                    raise SystemExit(f"{key}: anchor not found once in {rel}")
                path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        env = dict(os.environ)
        env["PYTHONPATH"] = f"{tree / 'src'};{tree};{mr.SHIM}"
        started = time.time()
        done = subprocess.run(
            [mr.PY, "-m", "pytest", "-q", "-p", "no:cacheprovider",
             f"--basetemp={evidence / 'pt' / ('combo-' + label)}", *REST],
            cwd=tree, env=env, capture_output=True, text=True, check=False,
        )  # fmt: skip
        lines = done.stdout.strip().splitlines()
        row = {
            "label": label,
            "mutants": ids,
            "rc": done.returncode,
            "summary": lines[-1] if lines else done.stderr.strip()[-300:],
            "failed": [line for line in lines if line.startswith(("FAILED", "ERROR"))][:10],
            "seconds": round(time.time() - started, 1),
        }
        print(json.dumps(row), flush=True)
        (evidence / f"combo-{label}.json").write_text(json.dumps(row, indent=2), encoding="utf-8")
    finally:
        for path, (data, digest) in touched.items():
            path.write_bytes(data)
            if sha(path) != digest:
                raise SystemExit(f"restore failed for {path}")
            if sha(worktree / path.relative_to(tree)) != digest:
                raise SystemExit(f"scratch copy differs from the worktree for {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
