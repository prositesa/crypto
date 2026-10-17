"""Planting harness of review H5. Works ONLY on the copy under work/ (never on the real tree).

Usage:
    python harness.py batch <batch-file.py> [--set fast|tripwires|contracts] [--out out.log]
        A batch file defines PLANTS: list of (id, relative path under work/, source text).
        All plants are written at once, the test set runs ONCE, the plants are removed again, and the
        output is searched for the file name of each plant (one line per plant: the failing tests
        and findings that name it) plus the lint-imports and ruff verdicts per plant.
    python harness.py scen <scenario-file.py> [name-filter] [--set fast|tripwires]
        A scenario file defines SCENARIOS: list of dict(name=, edits=[...], set=optional).
        edit forms: ("new", rel, content) | ("append", rel, text) | ("sub", rel, old, new)
        Each scenario: apply edits, run the tests, print failing test ids, run lint-imports and ruff
        over the edited files, restore.
"""

import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
LINT = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\lint-imports.exe"

SETS = {
    "tripwires": ["tests/architecture/test_tripwires.py"],
    "fast": [
        "tests/architecture/test_tripwires.py",
        "tests/architecture/test_process_boundaries.py",
        "tests/unit/boundary/test_scope_rule.py",
        "tests/unit/transport/test_surface.py",
        "tests/unit/transport/test_stream_policy.py",
        "tests/unit/binance_read/test_scope_law.py",
        "tests/unit/ctl/test_market_scope.py",
        "tests/unit/marketdata/test_static_rules.py",
        "tests/unit/marketcheck/test_static_rules.py",
    ],
    "contracts": ["tests/architecture/test_import_contracts.py", "tests/architecture/test_tripwires.py"],
    "stream": [
        "tests/unit/domain/test_stream_seam.py",
        "tests/unit/domain/test_stream_seam_bounds.py",
        "tests/unit/transport/test_stream_policy.py",
        "tests/unit/transport/test_surface.py",
        "tests/unit/binance_market/test_market_endpoints.py",
        "tests/unit/binance_market/test_stream_names.py",
        "tests/unit/binance_read/test_scope_law.py",
        "tests/architecture/test_tripwires.py",
    ],
}


def env_for_work() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{WORK / 'src'};{WORK}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    return env


def run_pytest(targets: list[str], extra: list[str] | None = None) -> tuple[int, str]:
    verbosity = "-vv" if os.environ.get("H5_VV") else "-q"
    cmd = [
        PY, "-m", "pytest", *targets, verbosity, "--tb=short", "-rf", "-p", "no:cacheprovider",
        "--rootdir", str(WORK), *(extra or []),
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
    done = subprocess.run(
        [PY, "-c", "import sys\nfrom importlinter.cli import lint_imports\nsys.exit(lint_imports(no_cache=True, no_logo=True))"],
        cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300, check=False,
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


def apply(edits: list[tuple[str, ...]]) -> dict[Path, str | None]:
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
        elif kind == "sub":
            text = path.read_text(encoding="utf-8")
            count = text.count(edit[2])
            if count != 1:
                raise SystemExit(f"edit target not unique/found in {rel}: {edit[2]!r} x{count}")
            path.write_text(text.replace(edit[2], edit[3]), encoding="utf-8", newline="\n")
        else:
            raise SystemExit(f"bad edit {kind}")
    return saved


def restore(saved: dict[Path, str | None]) -> None:
    for path, text in saved.items():
        if text is None:
            if path.exists():
                path.unlink()
            parent = path.parent
            while parent != WORK and parent.exists() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        else:
            path.write_text(text, encoding="utf-8", newline="\n")


def failing(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("FAILED ")]


def summary_line(output: str) -> str:
    lines = [line for line in output.splitlines() if re.search(r"\d+ (passed|failed)", line)]
    return lines[-1] if lines else "(no summary)"


def batch(batch_file: str, which: str, out: Path) -> None:
    module = load(Path(batch_file))
    plants = module.PLANTS  # type: ignore[attr-defined]
    edits = [("new", rel, src) for _id, rel, src in plants]
    saved = apply(edits)
    try:
        started = time.time()
        code, output = run_pytest(SETS[which])
        lint_code, lint_out = run_lint()
        ruff_out = run_ruff([rel for _id, rel, _src in plants])
        elapsed = time.time() - started
    finally:
        restore(saved)
    out.write_text(
        f"== pytest exit {code}, lint-imports exit {lint_code}, {elapsed:.0f}s\n{summary_line(output)}\n"
        f"\n==== FULL PYTEST OUTPUT\n{output}\n\n==== LINT\n{lint_out}\n\n==== RUFF\n{ruff_out}\n",
        encoding="utf-8",
    )
    fails = failing(output)
    print(f"pytest exit {code}: {summary_line(output)}; lint-imports exit {lint_code}")
    ruff_lines = ruff_out.splitlines()
    for plant_id, rel, _src in plants:
        stem = Path(rel).stem
        module_name = ".".join(Path(rel).with_suffix("").parts[1:]) if rel.startswith("src/") else stem
        tags = sorted({m for line in output.splitlines() if stem + ".py" in line for m in re.findall(r"\[((?:SCOPE|HYG|CLK|ENC|MON)[A-Z0-9-]*)\]", line)})
        failed_names = sorted({re.sub(r"^FAILED [^:]+::", "", f).split(" - ")[0] for f in fails if f"[{stem}]" in f or (f" {stem}" in f)})
        failed_names = [n[:70] for n in failed_names]
        lint_named = [line.strip()[:120] for line in lint_out.splitlines() if module_name in line]
        ruff_codes = sorted({m for line in ruff_lines if stem in line for m in re.findall(r": ([A-Z]+[0-9]+) ", line)})
        print(f"{plant_id:<34} tags={tags} failed={failed_names} lint={len(lint_named)} ruff={ruff_codes}")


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
            lint_code, lint_out = run_lint()
            files = [e[1] for e in scenario["edits"] if e[1].endswith(".py") and e[1].startswith("src/")]
            ruff_out = run_ruff(files)
            elapsed = time.time() - started
        finally:
            restore(saved)
        fails = failing(output)
        log = HERE / "out" / f"scen_{re.sub(r'[^A-Za-z0-9_.-]', '_', name)}.log"
        log.parent.mkdir(exist_ok=True)
        log.write_text(output + "\n==== LINT\n" + lint_out + "\n==== RUFF\n" + ruff_out, encoding="utf-8")
        broken = [line.strip() for line in lint_out.splitlines() if line.strip().endswith("BROKEN")]
        print(f"## {name}: pytest exit {code} ({summary_line(output)}), lint exit {lint_code}, "
              f"ruff findings {len([l for l in ruff_out.splitlines() if l.strip() and not l.startswith('Found')])}, {elapsed:.0f}s")
        for f in fails[:12]:
            print("   ", f[:230])
        if len(fails) > 12:
            print(f"    ... {len(fails) - 12} more failing")
        for b in broken:
            print("    LINT:", b)
        sys.stdout.flush()


def main() -> None:
    args = sys.argv[1:]
    which = "fast"
    if "--set" in args:
        index = args.index("--set")
        which = args[index + 1]
        del args[index : index + 2]
    out = HERE / "out" / "batch.log"
    if "--out" in args:
        index = args.index("--out")
        out = Path(args[index + 1])
        del args[index : index + 2]
    out.parent.mkdir(exist_ok=True)
    if args[0] == "batch":
        batch(args[1], which, out)
    elif args[0] == "scen":
        scenarios(args[1], args[2] if len(args) > 2 else None, which)


if __name__ == "__main__":
    main()
