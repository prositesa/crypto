"""Mutation driver for the E11 test-strength review (read-only on the reviewed tree).

Usage:
  linux:   /opt/venv/bin/python -I /src/.cache/mut-e11/driver.py <where> /work
           (inside `linux_gate.py run`; /work is the container's own snapshot = scratch copy)
  windows: python -I driver.py windows <scratch-root> <worktree-root>
           (the scratch root is a fresh copy of src/ in the OS temp dir; tests run from the
           worktree with PYTHONPATH pointing at the scratch src)
Every mutant is applied to the scratch copy only and restored byte-exact before the next one.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mutants import MUTANTS  # noqa: E402

TIMEOUT_S = 1500
FAIL_RE = re.compile(r"^(FAILED|ERROR) (\S+)(?: - (.*))?$")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_pytest(cwd: Path, env: dict[str, str], files: list[str], tag: str, extra: list[str]) -> dict:
    if os.name == "nt":
        basetemp = Path(__file__).resolve().parent / "bt" / tag
    else:
        basetemp = Path("/scratch/mut-e11") / tag
    # pytest creates only the last component of --basetemp; the parent must exist.
    basetemp.parent.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
        f"--basetemp={basetemp}", *extra, *files,
    ]
    start = time.monotonic()
    try:
        done = subprocess.run(
            command, cwd=cwd, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=TIMEOUT_S, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        return {"exit": "TIMEOUT", "seconds": round(time.monotonic() - start, 1),
                "failures": [], "tail": out[-1500:]}
    output = done.stdout + done.stderr
    failures = []
    for line in output.splitlines():
        match = FAIL_RE.match(line.strip())
        if match:
            failures.append(line.strip()[:400])
    summary = [line for line in output.splitlines() if re.search(r"\d+ (passed|failed|error)", line)]
    return {
        "exit": done.returncode,
        "seconds": round(time.monotonic() - start, 1),
        "failures": failures[:5],
        "summary": summary[-1] if summary else "",
        "tail": "" if done.returncode in (0, 1) else output[-3000:],
        "durations": [line for line in output.splitlines() if re.match(r"^\d+\.\d+s (call|setup|teardown)", line)][:40],
    }


def apply(path: Path, pairs: list[tuple[str, str]]) -> bytes:
    original = path.read_bytes()
    text = original.decode("utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"MUTANT TEXT NOT UNIQUE ({count}) in {path}: {old[:80]!r}")
        text = text.replace(old, new)
    if text.encode("utf-8") == original:
        raise SystemExit(f"MUTANT IS A NO-OP in {path}")
    compile(text, str(path), "exec")  # a syntax error would be an invalid mutant, not a kill
    path.write_bytes(text.encode("utf-8"))
    return original


def main() -> int:
    where = sys.argv[1]
    if where == "check":
        root = Path(sys.argv[2])
        for mutant in MUTANTS:
            text = (root / mutant["file"]).read_text(encoding="utf-8")
            for old, new in mutant["pairs"]:
                assert text.count(old) == 1, (mutant["id"], text.count(old), old[:60])
                text = text.replace(old, new)
            compile(text, mutant["file"], "exec")
        print(f"CHECK OK {len(MUTANTS)} mutants")
        return 0
    if where == "windows":
        scratch, tests_root = Path(sys.argv[2]), Path(sys.argv[3])
        env = {**os.environ, "PYTHONPATH": str(scratch / "src")}
        cwd = tests_root
    else:
        scratch = tests_root = Path(sys.argv[2])
        env = dict(os.environ)
        cwd = tests_root
    selected = [m for m in MUTANTS if m["where"] == where]
    files = sorted({f for m in selected for f in (*m["primary"], *m["secondary"])})
    originals = {m["file"]: sha((scratch / m["file"]).read_bytes()) for m in selected}
    print("MUT-E11 START", json.dumps({"where": where, "mutants": [m["id"] for m in selected],
                                       "files": files, "sha256": originals}), flush=True)
    baseline = run_pytest(cwd, env, files, "baseline", ["--durations=40"])
    print("MUT-E11 BASELINE", json.dumps(baseline), flush=True)
    if baseline["exit"] != 0:
        print("MUT-E11 BASELINE NOT GREEN: mutants not judged", flush=True)
        return 3
    results = []
    for mutant in selected:
        path = scratch / mutant["file"]
        original = apply(path, mutant["pairs"])
        try:
            stages = []
            verdict = "SURVIVED"
            for stage, group in (("primary", mutant["primary"]), ("secondary", mutant["secondary"])):
                if not group:
                    continue
                outcome = run_pytest(cwd, env, group, f"{mutant['id']}-{stage}", ["-x"])
                outcome.pop("durations", None)
                stages.append({"stage": stage, "files": group, **outcome})
                if outcome["exit"] == 0:
                    continue
                verdict = {1: "KILLED", "TIMEOUT": "TIMEOUT"}.get(outcome["exit"], "ERROR")
                break
        finally:
            path.write_bytes(original)
        restored = sha(path.read_bytes()) == originals[mutant["file"]]
        record = {"id": mutant["id"], "file": mutant["file"], "desc": mutant["desc"],
                  "verdict": verdict, "restored_byte_exact": restored, "stages": stages}
        results.append(record)
        print("MUT-E11 RESULT", json.dumps(record), flush=True)
        if not restored:
            print("MUT-E11 RESTORE FAILED", flush=True)
            return 4
    final = {m["file"]: sha((scratch / m["file"]).read_bytes()) for m in selected}
    counts = {v: sum(r["verdict"] == v for r in results) for v in ("KILLED", "SURVIVED", "TIMEOUT", "ERROR")}
    print("MUT-E11 SUMMARY", json.dumps({"where": where, "counts": counts,
                                         "restored": final == originals,
                                         "verdicts": {r["id"]: r["verdict"] for r in results}}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
