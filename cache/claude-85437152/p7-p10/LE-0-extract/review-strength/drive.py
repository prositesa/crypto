"""Adversarial reviewer mutation driver: scratch COPIES only, never the worktree.

usage: drive.py <phase: eng|own|killers> <evidence dir> [ids...]
  eng      re-run the engineer's named mutations (loaded from their mutate.py)
  own      run the reviewer's own mutants (own_mutants.py) against the branch's tests
  killers  run killer tests: pristine must PASS, each listed survivor must FAIL
"""

import concurrent.futures
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKTREE = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_2d4b76c0-7a4-8")
PYTHON = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SHIM = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
ENG_DRIVER = Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p7-p10\LE-0-extract\mutate.py")
WORKERS = 4
PROFILE = "gate"


def load_eng() -> list:
    saved = sys.argv
    sys.argv = ["mutate.py", str(HERE / "unused"), str(HERE / "unused")]
    try:
        spec = importlib.util.spec_from_file_location("eng_mutate", ENG_DRIVER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.argv = saved
    return [(i, "engineer", t, f, e) for i, t, f, e in module.MUTATIONS]


def load_own() -> list:
    spec = importlib.util.spec_from_file_location("own_mutants", HERE / "own_mutants.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.OWN


def prepare(root: Path, *, killers: bool) -> None:
    if root.exists():
        shutil.rmtree(root)
    (root / "tests" / "unit").mkdir(parents=True)
    shutil.copy2(WORKTREE / "pyproject.toml", root / "pyproject.toml")
    shutil.copytree(WORKTREE / "src" / "trader_domain", root / "src" / "trader_domain")
    for name in ("__init__.py", "conftest.py"):
        shutil.copy2(WORKTREE / "tests" / name, root / "tests" / name)
    shutil.copy2(WORKTREE / "tests" / "unit" / "__init__.py", root / "tests" / "unit" / "__init__.py")
    shutil.copytree(WORKTREE / "tests" / "unit" / "learn", root / "tests" / "unit" / "learn")
    if killers:
        shutil.copy2(HERE / "test_review_killers.py", root / "tests" / "unit" / "learn" / "test_review_killers.py")


def run_tests(root: Path, base: Path, label: str, paths: list[str], *, stop_first: bool) -> tuple[int, float, str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root), SHIM))
    env["PYTHONUTF8"] = "1"
    env["HYPOTHESIS_PROFILE"] = PROFILE
    args = [PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={base / label}"]
    if stop_first:
        args.append("-x")
    started = time.perf_counter()
    done = subprocess.run(
        [*args, *paths], cwd=root, env=env, capture_output=True, text=True, encoding="utf-8",
        check=False, timeout=2400,
    )
    elapsed = time.perf_counter() - started
    tail = "\n".join(done.stdout.strip().splitlines()[-8:])
    lines = [x for x in done.stdout.splitlines() if x.startswith(("FAILED", "ERROR"))]
    first = lines[0][:200] if lines else (tail.splitlines()[-1][:200] if tail else done.stderr[-200:])
    return done.returncode, elapsed, first, tail


def mutate_once(root: Path, base: Path, item, paths: list[str]) -> dict:
    ident, category, title, relative, edits = item
    target = root / relative
    pristine = target.read_bytes()
    before = hashlib.sha256(pristine).hexdigest()
    text = pristine.decode("utf-8")
    for old, new in edits:
        count = text.count(old)
        if count != 1:
            return {"id": ident, "category": category, "title": title, "file": relative,
                    "result": f"INVALID(old text x{count})", "first": old[:80], "s": 0}
        text = text.replace(old, new)
    target.write_bytes(text.encode("utf-8"))
    try:
        killer = bool(paths) and paths[0].endswith("test_review_killers.py")
        item_paths = [*paths, "-k", f"{ident.lower()}_"] if killer else paths
        code, elapsed, first, tail = run_tests(root, base, ident, item_paths, stop_first=True)
    finally:
        target.write_bytes(pristine)
    if hashlib.sha256(target.read_bytes()).hexdigest() != before:
        raise SystemExit(f"{ident}: restore hash mismatch")
    return {"id": ident, "category": category, "title": title, "file": relative,
            "result": {0: "SURVIVED", 1: "KILLED", 2: "KILLED(collection)", 5: "NO_TEST_SELECTED"}.get(code, f"EXIT{code}"),
            "exit": code, "first": first,
            "tail": tail, "s": round(elapsed, 1)}


def worker(index: int, items: list, base: Path, paths: list[str], *, killers: bool, scratch: Path) -> list[dict]:
    root = scratch / f"mutroot{index}"
    prepare(root, killers=killers)
    out = []
    for item in items:
        row = mutate_once(root, base, item, paths)
        print(row["id"], row["result"], row["first"][:120], flush=True)
        out.append(row)
    return out


def main() -> None:
    phase = sys.argv[1]
    evidence = Path(sys.argv[2])
    only = set(sys.argv[3:])
    evidence.mkdir(parents=True, exist_ok=True)
    scratch = evidence / f"roots-{phase}"
    base = evidence / f"pt-{phase}"
    killers = phase == "killers"
    if phase == "eng":
        items, paths = load_eng(), ["tests/unit/learn"]
    elif phase.startswith("own"):
        items, paths = load_own(), ["tests/unit/learn"]
    else:
        items, paths = load_own(), ["tests/unit/learn/test_review_killers.py"]
    if only:
        items = [x for x in items if x[0] in only]
    # Baseline on a pristine copy first.
    root0 = scratch / "baseline"
    prepare(root0, killers=killers)
    code, elapsed, first, tail = run_tests(root0, base, "baseline", paths, stop_first=False)
    baseline = {"exit": code, "s": round(elapsed, 1), "tail": tail}
    print("baseline", code, tail.splitlines()[-1] if tail else "", flush=True)
    if code != 0:
        (evidence / f"{phase}-baseline-FAILED.txt").write_text(tail, encoding="utf-8")
        raise SystemExit("baseline failed")
    chunks = [items[i::WORKERS] for i in range(WORKERS)]
    rows: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        futures = [pool.submit(worker, i, chunk, base, paths, killers=killers, scratch=scratch)
                   for i, chunk in enumerate(chunks) if chunk]
        for future in futures:
            rows.extend(future.result())
    order = {x[0]: n for n, x in enumerate(items)}
    rows.sort(key=lambda r: order[r["id"]])
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    head = (f"# Reviewer mutation phase '{phase}' ({stamp}; Windows .venv; HYPOTHESIS_PROFILE={PROFILE}; "
            f"scratch copies of {WORKTREE} at a06a5a563; paths {paths})\n\n"
            f"Baseline: exit {baseline['exit']}, {baseline['s']} s: `{baseline['tail'].splitlines()[-1] if baseline['tail'] else ''}`\n\n")
    table = ["| Id | Category | Mutation | File | Result | First failing test / summary | s |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        table.append(f"| {r['id']} | {r['category']} | {r['title']} | {r['file']} | {r['result']} | "
                     f"{r['first'].replace('|', '/')} | {r['s']} |")
    (evidence / f"{phase}.md").write_text(head + "\n".join(table) + "\n", encoding="utf-8")
    (evidence / f"{phase}.json").write_text(json.dumps({"baseline": baseline, "rows": rows}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
