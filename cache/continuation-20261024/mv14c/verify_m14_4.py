"""Recheck only M14-4 after repairing the 60-entry scoped engine test."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
COPY = HERE / "mutation-src"
PYTHON = ROOT / ".venv/Scripts/python.exe"
TARGET = "tests/unit/risk/test_engine_evaluate.py::test_rk_t06_twenty_gathered_entries_on_three_venues_are_decided_one_at_a_time"
OLD = "            lease = self._repository.admission(original.book)\n"
NEW = '            lease = self.__dict__.setdefault(("lease", original.book, original.venue), __import__("asyncio").Lock())\n'


def main() -> None:
    shutil.copytree(ROOT / "src", COPY, ignore=shutil.ignore_patterns("__pycache__"))
    canonical = (ROOT / "src/trader/risk/engine.py").read_bytes()
    assert canonical.count(OLD.encode()) == 1
    target = COPY / "trader/risk/engine.py"
    target.write_bytes(canonical.replace(OLD.encode(), NEW.encode()))
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{COPY};{ROOT}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        imported = subprocess.run(
            [str(PYTHON), "-c", "import trader.risk.engine; print(trader.risk.engine.__file__)"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert Path(imported).resolve() == target.resolve(), imported
        done = subprocess.run(
            [
                str(PYTHON),
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                f"--basetemp={HERE / 'pt-M14-4'}",
                TARGET,
            ],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        output = done.stdout + done.stderr
        (HERE / "M14-4.log").write_text(output, encoding="utf-8")
        killed = done.returncode == 1 and f"FAILED {TARGET}" in output
        result = {
            "id": "M14-4",
            "exit": done.returncode,
            "verdict": "KILLED" if killed else "SURVIVED" if done.returncode == 0 else "INFRA",
            "test": TARGET,
            "imported_engine": imported,
            "canonical_engine_sha256": hashlib.sha256(canonical).hexdigest(),
            "test_file_sha256": hashlib.sha256((ROOT / TARGET.split('::')[0]).read_bytes()).hexdigest(),
            "tail": output.strip().splitlines()[-1],
        }
        (HERE / "M14-4-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2), flush=True)
        assert killed, result
    finally:
        target.write_bytes(canonical)


if __name__ == "__main__":
    main()
