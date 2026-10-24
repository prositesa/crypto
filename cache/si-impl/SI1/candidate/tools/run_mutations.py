"""SB-SI1: run every mutation of .cache/si-impl/SI1/mutations.json on a scratch COPY, one at a time.

For a run label L: copy the scratch overlay tree's src/trader_safebox, tests/__init__.py and
tests/safebox to <worktree>/.cache/claude-85437152/SI1/mut-L/ (never the worktree's tracked
files), check every target file equals the candidate (its preimage sha256), run the unmutated
tests (they must PASS), then for each mutation: apply its edits, run its tests with the safe
box's own ini (tests/safebox/pytest.ini, --confcutdir tests/safebox, -x), expect RED, restore the
original bytes and check the sha256 again. Writes candidate/evidence/mutations/L.json.
Run: C:/Python314/python.exe -I run_mutations.py <label> [<one test file>]
With a test file, every mutation runs only that file (an informational pass: which mutations
that file alone kills); the pass then succeeds whatever the counts.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
WORKTREE = CANDIDATE.parents[3]
CATALOGUE = CANDIDATE.parent / "mutations.json"
PYTHON = WORKTREE.parents[2] / ".venv" / "Scripts" / "python.exe"
SUMMARY = re.compile(r"=+ (?P<text>.*?(?:passed|failed|error|no tests ran).*?) =+\s*$", re.M)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_tests(root: Path, tests: list[str]) -> tuple[int, str, float, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST", "PYTHON"))}
    env["PYTHONPATH"] = str(root / "src")
    env["PYTHONUTF8"] = "1"
    started = time.monotonic()
    done = subprocess.run(
        [str(PYTHON), "-m", "pytest", "-c", "tests/safebox/pytest.ini", "--confcutdir",
         "tests/safebox", "-x", "-q", "-p", "no:cacheprovider", "--tb=line",
         f"--basetemp={root / 'basetemp'}", *tests],
        cwd=root, env=env, capture_output=True, check=False, timeout=900,
    )  # fmt: skip
    seconds = round(time.monotonic() - started, 1)
    out = done.stdout.decode("utf-8", "backslashreplace")
    lines = [line for line in out.splitlines() if line.strip()]
    found = [line for line in lines if SUMMARY.search(line) or " in " in line and (
        "passed" in line or "failed" in line or "error" in line)]
    first = next((line for line in lines if line.startswith("FAILED ")), "")
    return done.returncode, (found or lines or [""])[-1].strip("= "), seconds, first


def main() -> int:
    label = sys.argv[1]
    only = sys.argv[2] if len(sys.argv) > 2 else None
    record_scratch = json.loads((CANDIDATE / "evidence" / "scratch-tree.json").read_bytes())
    scratch = Path(record_scratch["scratch"])
    root = WORKTREE / ".cache" / "claude-85437152" / "SI1" / f"mut-{label}"
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(scratch / "src" / "trader_safebox", root / "src" / "trader_safebox",
                    ignore=shutil.ignore_patterns("__pycache__"))  # fmt: skip
    shutil.copytree(scratch / "tests" / "safebox", root / "tests" / "safebox",
                    ignore=shutil.ignore_patterns("__pycache__"))  # fmt: skip
    shutil.copy2(scratch / "tests" / "__init__.py", root / "tests" / "__init__.py")
    catalogue = json.loads(CATALOGUE.read_bytes())
    tests = [only] if only else sorted({t for m in catalogue["mutations"] for t in m["tests"]})
    base_code, base_summary, base_seconds, _ = run_tests(root, tests)
    result = {"task": "SB-SI1 mutations", "label": label, "copy": str(root), "only": only,
              "catalogue_sha256": sha(CATALOGUE.read_bytes()), "tool_sha256": sha(Path(__file__).read_bytes()),
              "python": str(PYTHON), "baseline": {"exit": base_code, "summary": base_summary,
              "seconds": base_seconds}, "mutations": []}  # fmt: skip
    if base_code != 0:
        print("baseline is not green", base_summary, file=sys.stderr)
        return 2
    for mutation in catalogue["mutations"]:
        target = root / mutation["path"]
        original = target.read_bytes()
        assert sha(original) == mutation["preimage_sha256"], mutation["id"]
        text = original.decode("utf-8")
        for edit in mutation["edits"]:
            assert text.count(edit["old"]) == 1, (mutation["id"], edit["old"][:50])
            text = text.replace(edit["old"], edit["new"])
        target.write_bytes(text.encode("utf-8"))
        code, summary, seconds, first = run_tests(root, [only] if only else mutation["tests"])
        target.write_bytes(original)
        assert sha(target.read_bytes()) == mutation["preimage_sha256"], mutation["id"]
        outcome = "KILLED" if code == 1 else ("SURVIVED" if code == 0 else f"ERROR_EXIT_{code}")
        row = {"id": mutation["id"], "plan": mutation["plan"], "outcome": outcome,
               "exit": code, "summary": summary, "first_failure": first, "seconds": seconds}  # fmt: skip
        result["mutations"].append(row)
        print(mutation["id"], outcome, summary, flush=True)
    rows = result["mutations"]
    result["counts"] = {k: sum(1 for r in rows if r["outcome"] == k) for k in {r["outcome"] for r in rows}}
    final_code, final_summary, _, _ = run_tests(root, tests)
    result["after"] = {"exit": final_code, "summary": final_summary}
    out = CANDIDATE / "evidence" / "mutations"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{label}.json").write_bytes((json.dumps(result, indent=1) + "\n").encode())
    print(json.dumps(result["counts"]), "after:", final_summary)
    if only:
        return 0 if final_code == 0 else 1
    return 0 if set(result["counts"]) == {"KILLED"} and final_code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
