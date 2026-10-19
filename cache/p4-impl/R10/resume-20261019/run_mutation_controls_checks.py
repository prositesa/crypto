"""Record only the new R10 control module's statics and offline Linux tests."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
TEST = "tests/unit/risk/test_r10_mutation_controls.py"
PYTHON = str(ROOT / ".venv/Scripts/python.exe")
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
WATCHED = (
    TEST,
    "src/trader_domain/risk_evaluate.py",
    "src/trader_domain/risk_verify.py",
    "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_ceilings.py",
    "src/trader_domain/risk_replay.py",
    "src/trader_domain/risk_limits.py",
    "src/trader_domain/risk_state.py",
    "src/trader_domain/risk_stats.py",
    "src/trader_domain/risk_records.py",
    "src/trader_domain/risk_verdict.py",
    "tests/unit/risk/family_support.py",
    "tests/unit/risk/gate_support.py",
    "tests/unit/risk/input_support.py",
)


def hashes() -> dict[str, str]:
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in WATCHED}


def main() -> int:
    target = HERE / "mutation-controls-final.json"
    if target.exists():
        raise ValueError("Refuse to overwrite an existing focused receipt")
    before = hashes()
    commands = [
        ("ruff", [PYTHON, "-m", "ruff", "check", TEST]),
        ("format", [PYTHON, "-m", "ruff", "format", "--check", TEST]),
        ("mypy", [PYTHON, "-m", "mypy", "--strict", TEST]),
    ]
    program = (
        "import sys;from pathlib import Path;sys.path[:0]=['/repo','/repo/src'];"
        "from trader_domain import risk_evaluate,risk_verify,risk_replay;"
        "assert all(Path(m.__file__).resolve()==Path('/repo/src/trader_domain')/(m.__name__.split('.')[-1]+'.py') "
        "for m in (risk_evaluate,risk_verify,risk_replay));"
        "import pytest;raise SystemExit(pytest.main(['-q','-p','no:cacheprovider',"
        f"'{TEST}','--junitxml=/evidence/mutation-controls-final.xml']))"
    )
    commands.append(("linux", [
        "docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
        "-e", "HYPOTHESIS_PROFILE=gate", "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-v", f"{ROOT}:/repo:ro", "-v", f"{HERE}:/evidence:rw", "-w", "/repo", IMAGE,
        "/opt/venv/bin/python", "-I", "-B", "-c", program,
    ]))
    results = []
    for label, command in commands:
        started = datetime.now(timezone.utc).isoformat()
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180, check=False)
        finished = datetime.now(timezone.utc).isoformat()
        log = HERE / f"mutation-controls-final-{label}.log"
        with log.open("x", encoding="utf-8") as stream:
            stream.write(done.stdout + done.stderr)
        results.append(dict(label=label, command=command, started_utc=started,
                            finished_utc=finished, exit_code=done.returncode,
                            stdout=done.stdout, stderr=done.stderr,
                            log=log.name))
        print(json.dumps(dict(label=label, exit_code=done.returncode,
                              output=(done.stdout + done.stderr).strip())), flush=True)
        if done.returncode:
            break
    after = hashes()
    payload = dict(scope="Only new direct R10 controls, no mutation batch or full phase gate",
                   image_id=IMAGE, hashes_before=before, hashes_after=after,
                   watched_files_unchanged=before == after, commands=results,
                   canonical_source_edits=0, mutants_executed=0,
                   complete=len(results) == 4 and all(r["exit_code"] == 0 for r in results))
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
    if before != after:
        return 3
    return 0 if payload["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
