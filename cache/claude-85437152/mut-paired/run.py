"""Mutations of brain_paired_eval on a scratch COPY of src (never the worktree's src)."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parents[2]
COPY = HERE / "src"
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
TESTS = "tests/unit/brain/test_paired_eval.py"


def pytest(env: dict[str, str], name: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "--basetemp=" + str(HERE / "pt" / name), *extra],
        cwd=TREE, env=env, capture_output=True, text=True, timeout=900, check=False,
    )


def main() -> None:
    if COPY.exists():
        shutil.rmtree(COPY)
    shutil.copytree(TREE / "src", COPY, ignore=shutil.ignore_patterns("__pycache__"))
    mutations = json.loads((HERE / "mutations.json").read_text(encoding="utf-8"))
    chosen = set(sys.argv[1:])
    env = {**os.environ, "PYTHONPATH": str(COPY)}
    lines = []
    for mutation in mutations:
        if chosen and mutation["id"] not in chosen:
            continue
        target = COPY / Path(mutation["path"]).relative_to("src")
        original = target.read_bytes()
        text = original.decode("utf-8")
        count = text.count(mutation["old"])
        if count != 1:
            lines.append(f"{mutation['id']} OLD_FOUND_{count}")
            continue
        target.write_bytes(text.replace(mutation["old"], mutation["new"]).encode("utf-8"))
        try:
            run = pytest(env, mutation["id"], "-x", *mutation["tests"])
        finally:
            target.write_bytes(original)
        tail = [line for line in run.stdout.splitlines() if line.strip()][-1:]
        verdict = "KILLED" if run.returncode != 0 else "SURVIVED"
        lines.append(f"{mutation['id']} {verdict} rc={run.returncode} {tail[0] if tail else ''}")
    control = pytest(env, "control", TESTS)
    probe = subprocess.run(
        [PYTHON, "-c", "import trader_domain.brain_paired_eval as m; print(m.__file__)"],
        cwd=TREE, env=env, capture_output=True, text=True, check=False,
    )
    for line in lines:
        print(line)
    print("control rc", control.returncode, control.stdout.strip().splitlines()[-1:])
    print("module from", probe.stdout.strip())


main()
