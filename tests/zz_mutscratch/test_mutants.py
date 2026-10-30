"""Scratch mutation harness for the review of claude/p5-paper-delta. Never committed.

Each mutant is applied to its own copy of the container's /work tree (never to the laptop
worktree); the copy runs the Paper suites in a child pytest and is removed afterwards.
"""

import concurrent.futures
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DELTA = "src/trader/store/repos/paper_delta.py"
REPO = "src/trader/store/repos/paper.py"
VENUE = "src/trader/adapters/paper/venue.py"
TESTS = ("tests/unit/paper", "tests/contract/venue/test_paper_venue.py")
BASELINE_EXTRA = (
    "tests/architecture/test_tripwires.py",
    "tests/architecture/test_venue_static.py",
)

MUTANTS: list[tuple[str, str | None, str, str, str]] = [
    ("M00", None, "", "", "baseline, no mutation"),
    (
        "D01",
        DELTA,
        "    return type(old) is type(new) and type(old) not in {dict, list} and old == new",
        "    return type(old) not in {dict, list} and old == new",
        "diff: bool/int treated as the same scalar",
    ),
    (
        "D02",
        DELTA,
        "        if len(new) < len(old):",
        "        if False:",
        "diff: list shortening never emitted",
    ),
    (
        "D03",
        DELTA,
        "    if type(step) is not int or not 0 <= step <= len(node) - (0 if append else 1):",
        "    if type(step) is not int or not 0 <= step <= len(node):",
        "apply: index == len accepted for a non-append step",
    ),
    (
        "D04",
        DELTA,
        "not 0 <= value < len(target)",
        "not 0 <= value <= len(target)",
        "apply: no-op trim accepted",
    ),
    (
        "D05",
        DELTA,
        "    if id(child) not in fresh:",
        "    if False:",
        "apply: copy-on-write disabled (base mutated in place)",
    ),
    (
        "D06",
        DELTA,
        "        if type(last) is not str or last not in node:",
        "        if type(last) is not str:",
        "apply: set may add a new object key",
    ),
    (
        "P01",
        REPO,
        '        if type(digest) is not str or payload["base_sha256"] != base_sha256:',
        "        if type(digest) is not str:",
        "_stored: base_sha256 binding not checked",
    ),
    (
        "P02",
        REPO,
        "        if chain is None or not change or chain.delta_bytes + size >= chain.checkpoint_size:",
        "        if chain is None or not change:",
        "_storage: no checkpoint after genesis",
    ),
    (
        "P03",
        REPO,
        "        return trust is not None and trust.writer() is writer and trust.fingerprint == fingerprint",
        "        return trust is not None and trust.writer() is writer",
        "_trusted: writer fingerprint ignored",
    ),
    (
        "P04",
        REPO,
        '        """Rows the transitions appended since the last verification changed."""\n'
        "        if chain.fills_removed:",
        '        """Rows the transitions appended since the last verification changed."""\n'
        "        return\n"
        "        if chain.fills_removed:",
        "_verify_changed: own appended mirror rows never verified",
    ),
    (
        "P05",
        REPO,
        "        if len(present) != len(chain.fills):",
        "        if False:",
        "_replay_mirrors: a fill dropped from the transition is kept",
    ),
    (
        "P06",
        REPO,
        "        if start == len(chain.revisions) - 1:\n            return [chain.latest]",
        "        if stop == len(chain.revisions):\n            return [chain.latest]",
        "_rebuild: any range ending at latest returns only latest",
    ),
    (
        "P07",
        REPO,
        "        if self.financial is not None and self._unpublished:",
        "        if False:",
        "_consume: unpublished financial native transition accepted",
    ),
    (
        "P08",
        REPO,
        "            self._financial_cut = known.cut\n            return",
        "            return",
        "_financial_event: own published cut not installed",
    ),
    (
        "P09",
        REPO,
        "                self._trust = _Trust(weakref.ref(writer), self._fingerprint(writer))\n"
        "                self._known.update(known)",
        "                self._known.update(known)",
        "commit: trust not advanced past own commit",
    ),
    (
        "P10",
        REPO,
        "            if trusted:\n                # Only the cursor row",
        "            if True:\n                # Only the cursor row",
        "acknowledge: trust installed although the replay was not trusted",
    ),
    (
        "P11",
        REPO,
        "        elif transition.operation_id in chain.operations:",
        "        elif False:",
        "_transition_event: repeated operation id accepted",
    ),
    (
        "P12",
        REPO,
        "        if incremental:\n            audit.verify_new()",
        "        if incremental:\n            pass",
        "_sync: incremental path skips audit chain verification",
    ),
    (
        "V01",
        VENUE,
        "                self.financial_store is None\n                and self._saved is not None",
        "                self._saved is not None",
        "refresh: no-op skip also with a financial owner",
    ),
    (
        "V02",
        VENUE,
        "            ) or any(\n"
        "                getattr(old, name) != getattr(new, name)\n"
        "                for name in type(old).model_fields\n"
        "                if name not in instant\n"
        "            ):",
        "            ):",
        "_quiet: engine record fields not compared",
    ),
]


def _ignore(directory: str, names: list[str]) -> set[str]:
    skip = {".git", "__pycache__", "zz_mutscratch"}
    return {name for name in names if name in skip}


def _run(base: Path, mutant: tuple[str, str | None, str, str, str]) -> tuple[str, str, int, str]:
    ident, rel, old, new, _ = mutant
    dst = base / ident
    shutil.copytree(ROOT, dst, ignore=_ignore)
    try:
        if rel is not None:
            path = dst / rel
            data = path.read_bytes()
            eol = "\r\n" if b"\r\n" in data else "\n"
            before, after = old.replace("\n", eol).encode(), new.replace("\n", eol).encode()
            if data.count(before) != 1:
                return ident, "NOMATCH", -1, str(data.count(before))
            path.write_bytes(data.replace(before, after))
        env = dict(os.environ, PYTHONPATH=str(dst / "src"), PYTHONDONTWRITEBYTECODE="1")
        probe = subprocess.run(
            [sys.executable, "-c", "import trader.store.repos.paper as p; print(p.__file__)"],
            cwd=dst,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if str(dst) not in probe.stdout:
            return ident, "WRONG_IMPORT", -2, (probe.stdout + probe.stderr)[-400:]
        tests = TESTS + (BASELINE_EXTRA if rel is None else ())
        result = subprocess.run(
            [
                sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
                "-o", "faulthandler_timeout=0", f"--basetemp={dst}/bt", *tests,
            ],  # fmt: skip
            cwd=dst,
            env=env,
            capture_output=True,
            text=True,
            timeout=3000,
            check=False,
        )
        lines = result.stdout.splitlines()
        detail = [line for line in lines if line.startswith(("FAILED", "ERROR"))][:3]
        tail = lines[-1] if lines else ""
        status = "SURVIVED" if result.returncode == 0 else "KILLED"
        return ident, status, result.returncode, " || ".join([*detail, tail])[:900]
    finally:
        shutil.rmtree(dst, ignore_errors=True)


def test_mutants(tmp_path: Path) -> None:
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_run, tmp_path, mutant) for mutant in MUTANTS]
        results = [future.result() for future in futures]
    descriptions = {mutant[0]: mutant[4] for mutant in MUTANTS}
    for ident, status, code, detail in results:
        print(f"MUT|{ident}|{status}|{code}|{descriptions[ident]}|{detail}", flush=True)
    baseline = next(row for row in results if row[0] == "M00")
    assert baseline[1] == "SURVIVED", baseline
