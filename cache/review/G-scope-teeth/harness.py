"""Mutation harness for the scope/tripwire review. Works ONLY on the copy under work/.

Usage: python harness.py <scenario-file.py> [name-filter] [--targets t1,t2]
A scenario file defines SCENARIOS: list of dict(name=, edits=[...], targets=[...]).
edit forms: ("new", rel, content) | ("append", rel, text) | ("sub", rel, old, new) | ("subs", rel, old, new) (all occurrences)
Each scenario: apply edits, run pytest on the targets (copy tree, PYTHONPATH on the copy), print failing test ids, restore.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
DEFAULT_TARGETS = [
    "tests/architecture/test_tripwires.py",
    "tests/architecture/test_import_contracts.py",
    "tests/unit/transport/test_surface.py",
    "tests/unit/boundary/test_scope_rule.py",
]


def run_pytest(targets: list[str], utf8: bool = False) -> tuple[int, list[str], str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{WORK / 'src'};{WORK}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    if utf8:
        env["PYTHONUTF8"] = "1"
    cmd = [
        PY, "-m", "pytest", *targets, "-q", "--tb=line", "-rf", "-p", "no:cacheprovider",
        "--rootdir", str(WORK),
    ]
    if os.environ.get("HARNESS_X"):
        cmd.append("-x")
    done = subprocess.run(cmd, cwd=WORK, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900, check=False)
    out = done.stdout + done.stderr
    failed = [line for line in out.splitlines() if line.startswith("FAILED ")]
    return done.returncode, failed, out


def apply(edits):
    saved: dict[Path, str | None] = {}
    for edit in edits:
        kind, rel = edit[0], edit[1]
        path = WORK / rel
        if path not in saved:
            saved[path] = path.read_text(encoding="utf-8") if path.exists() else None
        if kind == "new":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(edit[2], encoding="utf-8", newline="\n")
        elif kind == "append":
            path.write_text(path.read_text(encoding="utf-8") + edit[2], encoding="utf-8", newline="\n")
        elif kind in ("sub", "subs"):
            text = path.read_text(encoding="utf-8")
            count = text.count(edit[2])
            if count == 0 or (kind == "sub" and count != 1):
                raise SystemExit(f"edit target not unique/found in {rel}: {edit[2]!r} x{count}")
            path.write_text(text.replace(edit[2], edit[3]), encoding="utf-8", newline="\n")
        else:
            raise SystemExit(f"bad edit {kind}")
    return saved


def restore(saved):
    for path, text in saved.items():
        if text is None:
            if path.exists():
                path.unlink()
        else:
            path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    scen_file = Path(sys.argv[1])
    flt = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else None
    targets_override = None
    for arg in sys.argv[2:]:
        if arg.startswith("--targets="):
            targets_override = arg.split("=", 1)[1].split(",")
    ns: dict = {}
    exec(compile(scen_file.read_text(encoding="utf-8"), str(scen_file), "exec"), ns)
    for scenario in ns["SCENARIOS"]:
        if flt and flt not in scenario["name"]:
            continue
        targets = targets_override or scenario.get("targets") or DEFAULT_TARGETS
        saved = apply(scenario["edits"])
        started = time.time()
        try:
            code, failed, out = run_pytest(targets)
        finally:
            restore(saved)
        verdict = "CAUGHT" if code != 0 else "NOT-CAUGHT"
        print(f"=== {scenario['name']}: {verdict} (exit {code}, {len(failed)} failing, {time.time() - started:.0f}s)")
        for line in failed[:8]:
            print("    " + line[:220])
        if len(failed) > 8:
            print(f"    ... {len(failed) - 8} more")
        if code != 0 and not failed:
            print("    (no FAILED lines; tail follows)")
            print("\n".join(out.splitlines()[-8:]))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
