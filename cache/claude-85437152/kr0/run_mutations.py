"""KR0 mutation runner: each mutation on its own scratch copy, all in parallel (Windows leg).

Usage: python -I run_mutations.py <worktree root> <mutations.json> <out dir>
A fresh copy of src, tests, pyproject.toml and deps is made for every mutation under
.cache/claude-85437152/mut/kr0-<id>; the baseline copy (no edit) runs the union of the tests.
A mutation is KILLED when its tests exit non-zero with at least one failure; the baseline must pass.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
MUTATIONS = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
OUT = Path(sys.argv[3]).resolve()
PYTHON = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SCRATCH = ROOT / ".cache" / "claude-85437152" / "mut"
COPIED = ("src", "tests", "pyproject.toml", "deps")
SUMMARY = re.compile(r"(\d+) (failed|passed|error|errors|skipped)")


def fresh_copy(name: str) -> Path:
    target = SCRATCH / name
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache")
    for item in COPIED:
        source = ROOT / item
        if source.is_dir():
            shutil.copytree(source, target / item, ignore=ignore)
        else:
            shutil.copy2(source, target / item)
    return target


def run(name: str, tree: Path, tests: list[str]) -> dict[str, object]:
    env = dict(os.environ, PYTHONPATH=str(tree / "src"))
    command = [
        PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider",
        f"--basetemp={ROOT / '.cache' / 'claude-85437152' / 'pt' / ('mut-' + name)}",
        *tests,
    ]  # fmt: skip
    done = subprocess.run(  # noqa: S603 - the venv interpreter on a scratch copy
        command, cwd=tree, env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace", check=False,
    )  # fmt: skip
    (OUT / f"{name}.log").write_text(done.stdout + done.stderr, encoding="utf-8")
    tail = (done.stdout.strip().splitlines() or [""])[-1]
    counts = {kind: int(number) for number, kind in SUMMARY.findall(tail)}
    return {"name": name, "exit": done.returncode, "tail": tail, "counts": counts}


def mutate(mutation: dict[str, object]) -> dict[str, object]:
    name = f"kr0-{mutation['id']}"
    tree = fresh_copy(name)
    path = tree / str(mutation["path"])
    text = path.read_text(encoding="utf-8")
    old, new = str(mutation["old"]), str(mutation["new"])
    occurrences = text.count(old)
    if occurrences != 1:
        return {"name": name, "exit": -1, "tail": f"old occurs {occurrences} times", "counts": {}}
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    tests = mutation.get("windows_tests", mutation["tests"])
    result = run(name, tree, list(tests))  # type: ignore[arg-type]
    failed = result["counts"].get("failed", 0) + result["counts"].get("error", 0)  # type: ignore[union-attr]
    result["killed"] = result["exit"] != 0 and failed > 0
    result["id"] = mutation["id"]
    return result


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    union = sorted(
        {test for mutation in MUTATIONS for test in mutation.get("windows_tests", mutation["tests"])}
    )
    with ThreadPoolExecutor(max_workers=len(MUTATIONS) + 1) as pool:
        baseline_future = pool.submit(lambda: run("kr0-baseline", fresh_copy("kr0-baseline"), union))
        results = list(pool.map(mutate, MUTATIONS))
        baseline = baseline_future.result()
    report = {"baseline": baseline, "mutations": results}
    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("baseline:", baseline["exit"], baseline["tail"])
    for result in results:
        print(result["id"], "KILLED" if result.get("killed") else "SURVIVED", result["exit"],
              result["tail"])  # fmt: skip


if __name__ == "__main__":
    main()
