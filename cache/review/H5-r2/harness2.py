"""Planting harness of review H5-r2. Works ONLY on the copy under work/ (never on the real tree).

Usage:
    python -I harness.py baseline [--set NAME]
    python -I harness.py scen <scenario-file.py> [name-filter] [--set NAME]
        A scenario file defines SCENARIOS: list of dict(name=, edits=[...], set=optional,
        targets=optional extra test paths, lint=True/False).
        edit forms: ("new", rel, content) | ("append", rel, text) | ("sub", rel, old, new)
        Each scenario: apply edits, run the tests, print failing test ids, run lint-imports and ruff
        over the edited src files, then restore the files byte for byte.
"""

import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / os.environ.get("H5_WORK", "work")
OUT = HERE / os.environ.get("H5_OUT", "out")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"

TEETH = [
    "tests/architecture/test_tripwires.py",
    "tests/architecture/test_process_boundaries.py",
    "tests/unit/boundary/test_scope_rule.py",
    "tests/unit/transport/test_surface.py",
    "tests/unit/transport/test_stream_policy.py",
    "tests/unit/binance_read/test_scope_law.py",
    "tests/unit/ctl/test_market_scope.py",
    "tests/unit/marketdata/test_static_rules.py",
    "tests/unit/marketcheck/test_static_rules.py",
]
SETS = {
    "teeth": TEETH,
    "teeth+seam": [
        *TEETH,
        "tests/unit/domain/test_stream_seam.py",
        "tests/unit/domain/test_stream_seam_bounds.py",
        "tests/unit/binance_market/test_market_endpoints.py",
        "tests/unit/binance_market/test_stream_names.py",
    ],
    "teeth+ws": [*TEETH, "tests/contract/stream"],
    "teeth+market": [*TEETH, "tests/unit/binance_market", "tests/unit/ctl/test_market_entry.py"],
}


def env_for_work() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{WORK / 'src'};{WORK}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    return env


def run_pytest(targets: list[str]) -> tuple[int, str]:
    cmd = [
        PY, "-m", "pytest", *targets, "-q", "--tb=line", "-rf", "-p", "no:cacheprovider",
        "--rootdir", str(WORK),
    ]
    done = subprocess.run(
        cmd, cwd=WORK, env=env_for_work(), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=1500, check=False,
    )
    return done.returncode, done.stdout + done.stderr


def run_lint() -> tuple[int, str]:
    env = env_for_work()
    env["PYTHONIOENCODING"] = "utf-8"
    env["COLUMNS"] = "1000"
    env["NO_COLOR"] = "1"
    code = (
        "import sys\nfrom importlinter.cli import lint_imports\n"
        "sys.exit(lint_imports(no_cache=True, no_logo=True))"
    )
    done = subprocess.run(
        [PY, "-c", code], cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=600, check=False,
    )
    return done.returncode, done.stdout + done.stderr


def run_ruff(files: list[str]) -> str:
    if not files:
        return ""
    done = subprocess.run(
        [PY, "-m", "ruff", "check", "--no-cache", "--output-format", "concise", *files],
        cwd=WORK, env=env_for_work(), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=300, check=False,
    )
    return done.stdout + done.stderr


def load(path: Path) -> object:
    spec = importlib.util.spec_from_file_location("planted", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply(edits: list[tuple[str, ...]]) -> dict[Path, bytes | None]:
    saved: dict[Path, bytes | None] = {}
    for edit in edits:
        kind, rel = edit[0], edit[1]
        path = WORK / rel
        if path not in saved:
            saved[path] = path.read_bytes() if path.exists() else None
        if kind == "new":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(edit[2], encoding="utf-8", newline="\n")
        elif kind == "append":
            path.write_text(path.read_text(encoding="utf-8") + edit[2], encoding="utf-8", newline="")
        elif kind == "sub":
            text = path.read_text(encoding="utf-8")
            count = text.count(edit[2])
            if count != 1:
                raise SystemExit(f"edit target not unique/found in {rel}: {edit[2]!r} x{count}")
            path.write_text(text.replace(edit[2], edit[3]), encoding="utf-8", newline="")
        else:
            raise SystemExit(f"bad edit {kind}")
    return saved


def restore(saved: dict[Path, bytes | None]) -> None:
    for path, data in saved.items():
        if data is None:
            if path.exists():
                path.unlink()
            parent = path.parent
            while parent != WORK and parent.exists() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        else:
            path.write_bytes(data)


def failing(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith(("FAILED ", "ERROR "))]


def summary_line(output: str) -> str:
    lines = [line for line in output.splitlines() if re.search(r"\d+ (passed|failed|error)", line)]
    return lines[-1] if lines else "(no summary)"


def report(name: str, code: int, output: str, lint_code: int, lint_out: str, ruff_out: str,
           elapsed: float) -> None:
    fails = failing(output)
    log = OUT / f"scen_{re.sub(r'[^A-Za-z0-9_.-]', '_', name)[:90]}.log"
    log.parent.mkdir(exist_ok=True)
    log.write_text(output + "\n==== LINT\n" + lint_out + "\n==== RUFF\n" + ruff_out, encoding="utf-8")
    broken = [line.strip() for line in lint_out.splitlines() if line.strip().endswith("BROKEN")]
    ruff_lines = [
        line for line in ruff_out.splitlines()
        if line.strip() and not line.startswith(("Found", "All checks", "[*]", "No fixes"))
    ]
    caught = code != 0 or lint_code != 0 or bool(ruff_lines)
    print(f"## {name}: {'CAUGHT' if caught else 'SURVIVED'} | pytest exit {code} "
          f"({summary_line(output)}), lint exit {lint_code}, ruff findings {len(ruff_lines)}, "
          f"{elapsed:.0f}s")
    for line in fails[:14]:
        print("   ", line[:240])
    if len(fails) > 14:
        print(f"    ... {len(fails) - 14} more failing")
    for line in broken:
        print("    LINT:", line)
    for line in ruff_lines[:6]:
        print("    RUFF:", line[:200])
    sys.stdout.flush()


def scenarios(scen_file: str, name_filter: str | None, which: str) -> None:
    module = load(Path(scen_file))
    for scenario in module.SCENARIOS:  # type: ignore[attr-defined]
        name = scenario["name"]
        if name_filter and name_filter not in name:
            continue
        saved = apply(scenario["edits"])
        try:
            started = time.time()
            set_name = scenario.get("set", which)
            code, output = run_pytest(SETS[set_name] + scenario.get("targets", []))
            if scenario.get("lint", True):
                lint_code, lint_out = run_lint()
            else:
                lint_code, lint_out = 0, "(lint skipped)"
            files = [e[1] for e in scenario["edits"] if e[1].endswith(".py") and e[1].startswith("src/")]
            ruff_out = run_ruff(files)
            elapsed = time.time() - started
        finally:
            restore(saved)
        report(name, code, output, lint_code, lint_out, ruff_out, elapsed)


def baseline(which: str) -> None:
    started = time.time()
    code, output = run_pytest(SETS[which])
    lint_code, lint_out = run_lint()
    report(f"BASELINE {which}", code, output, lint_code, lint_out, "", time.time() - started)
    print(lint_out[-600:])


def main() -> None:
    args = sys.argv[1:]
    which = "teeth"
    if "--set" in args:
        index = args.index("--set")
        which = args[index + 1]
        del args[index : index + 2]
    if args[0] == "baseline":
        baseline(which)
    elif args[0] == "check":
        module = load(Path(args[1]))
        for scenario in module.SCENARIOS:  # type: ignore[attr-defined]
            saved = apply(scenario["edits"])
            try:
                for edit in scenario["edits"]:
                    if edit[1].endswith(".py"):
                        compile((WORK / edit[1]).read_text(encoding="utf-8"), edit[1], "exec")
            except SyntaxError as error:
                print("SYNTAX", scenario["name"], error)
            finally:
                restore(saved)
            print("ok", scenario["name"])
    elif args[0] == "scen":
        scenarios(args[1], args[2] if len(args) > 2 else None, which)


if __name__ == "__main__":
    main()
