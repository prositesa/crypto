"""Mutation harness for PR #27. Run: venv python -I harness.py [ids...]

Scanner mutants are applied to a scratch copy of trader/obs under <worktree>/.tmp-mut/src and
imported through PYTHONPATH; the tracked file is never touched. Arch mutants (pyproject.toml,
obs/__init__.py) must be read in place by the tests, so they are written in place and restored
byte-exact in a finally block, with a sha256 check. Every restore is verified.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mutants import MUTANTS, PRELUDE  # noqa: E402

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-14")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SCRATCH = WT / ".tmp-mut" / "src"
LOGS = Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\g1\27")
SCANNER_TESTS = ["tests/security/test_secret_sinks.py"]
ARCH_TESTS = [
    "tests/architecture/test_tripwires.py",
    "tests/architecture/test_import_contracts_sb.py",
    "tests/architecture/test_import_contracts.py",
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def env_for(src: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(src)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def build_scratch() -> None:
    if SCRATCH.parent.exists():
        shutil.rmtree(SCRATCH.parent)
    (SCRATCH / "trader" / "obs").mkdir(parents=True)
    for rel in ("trader/__init__.py", "trader/obs/__init__.py", "trader/obs/sink_scanner.py"):
        data = (WT / "src" / rel).read_bytes()
        (SCRATCH / rel).write_bytes(data)
        assert sha((SCRATCH / rel).read_bytes()) == sha(data)


def run_pytest(tests: list[str], src: Path, extra: list[str]) -> tuple[int, str, float]:
    start = time.monotonic()
    proc = subprocess.run(
        [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", *extra, *tests],
        cwd=WT,
        env=env_for(src),
        capture_output=True,
        text=True,
        timeout=1800,
    )
    return proc.returncode, proc.stdout + proc.stderr, time.monotonic() - start


def run_probe(probe: str, src: Path) -> tuple[int, str]:
    code = PRELUDE + "import trader.obs.sink_scanner as _m\nprint('module', _m.__file__)\n" + probe
    proc = subprocess.run(
        [PY, "-c", code], cwd=str(src), env=env_for(src), capture_output=True, text=True,
        timeout=120,
    )
    return proc.returncode, proc.stdout + proc.stderr


def tail(text: str, lines: int = 6) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


def main() -> None:
    wanted = set(sys.argv[1:])
    LOGS.mkdir(parents=True, exist_ok=True)
    build_scratch()
    results = []
    for mid, target, suite, old, new, probe in MUTANTS:
        if wanted and mid not in wanted:
            continue
        if suite == "scanner":
            path = SCRATCH / Path(target).relative_to("src")
            src = SCRATCH
            tests, extra = SCANNER_TESTS, []
        else:
            path = WT / target
            src = WT / "src"
            # The deselected test fails on the Windows baseline too (CRLF from write_text in
            # build_fixture_project); it is untouched by the PR and passes on Linux.
            tests, extra = ARCH_TESTS, [
                "-x",
                "--deselect",
                "tests/architecture/test_import_contracts.py::"
                "test_native_fixture_uses_the_pinned_plugin_and_its_own_complete_product_mirror",
            ]
        original = path.read_bytes()
        original_sha = sha(original)
        old_b, new_b = old.encode(), new.encode()
        count = original.count(old_b)
        if count != 1:
            results.append({"id": mid, "status": "BAD-ANCHOR", "count": count})
            print(mid, "BAD-ANCHOR", count, flush=True)
            continue
        probe_original = None
        if probe is not None and suite == "scanner":
            probe_original = run_probe(probe, src)
        try:
            path.write_bytes(original.replace(old_b, new_b))
            rc, out, secs = run_pytest(tests, src, extra)
            probe_mutant = run_probe(probe, src) if probe is not None else None
        finally:
            path.write_bytes(original)
            restored = sha(path.read_bytes())
        if restored != original_sha:
            raise SystemExit(f"RESTORE FAILED for {mid} at {path}")
        status = "SURVIVED" if rc == 0 else ("KILLED" if rc == 1 else f"ERROR-rc{rc}")
        row = {
            "id": mid,
            "target": target,
            "suite": suite,
            "status": status,
            "pytest_rc": rc,
            "seconds": round(secs, 1),
            "restored_sha256": restored,
            "pytest_tail": tail(out),
        }
        if probe is not None:
            row["probe_on_original_rc"] = probe_original[0] if probe_original else None
            row["probe_on_mutant_rc"] = probe_mutant[0] if probe_mutant else None
            row["probe_on_original_tail"] = tail(probe_original[1], 3) if probe_original else None
            row["probe_on_mutant_tail"] = tail(probe_mutant[1], 3) if probe_mutant else None
        (LOGS / f"{mid}.log").write_text(
            f"mutant {mid}\ntarget {target}\n--- old\n{old}\n+++ new\n{new}\n\n"
            f"pytest rc={rc} ({secs:.1f}s)\n{out}\n"
            + (f"\nprobe on original rc={probe_original[0]}\n{probe_original[1]}" if probe_original else "")
            + (f"\nprobe on mutant rc={probe_mutant[0]}\n{probe_mutant[1]}" if probe_mutant else ""),
            encoding="utf-8",
        )
        results.append(row)
        print(mid, status, f"probe orig={row.get('probe_on_original_rc')} mut={row.get('probe_on_mutant_rc')}", flush=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    (LOGS / f"summary-{stamp}.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("summary", LOGS / f"summary-{stamp}.json")


if __name__ == "__main__":
    main()
