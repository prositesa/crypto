"""Run only the new MV7 review regressions and changed provenance assertion."""

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
PREFIX = "windows-review-r2"
PATHS = sorted((ROOT / "src/trader/adapters/bybit").glob("*.py")) + sorted(
    (ROOT / "tests/unit/adapters/bybit").rglob("*.py")
)


def hashes():
    return {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in PATHS
    }


before = hashes()
command = [
    str(ROOT / ".venv/Scripts/python.exe"), "-B", "-m", "pytest", "-q",
    "-p", "no:cacheprovider",
    f"--basetemp={OUT / 'pytest-review-r2'}",
    f"--junitxml={OUT / (PREFIX + '.xml')}",
    "tests/unit/adapters/bybit/test_review_regressions.py",
    "tests/unit/adapters/bybit/test_parse_market.py::test_the_risk_limit_tiers_are_a_notional_bracket_table",
]
started = datetime.now(timezone.utc).isoformat()
with (OUT / (PREFIX + '.log')).open("w", encoding="utf-8") as log:
    completed = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
after = hashes()
record = {
    "started_utc": started,
    "finished_utc": datetime.now(timezone.utc).isoformat(),
    "command": command,
    "exit": completed.returncode,
    "before": before,
    "after": after,
    "unchanged": before == after,
}
(OUT / (PREFIX + '-evidence.json')).write_text(json.dumps(record, indent=2), encoding="utf-8")
print(json.dumps({k: record[k] for k in ("exit", "unchanged", "started_utc", "finished_utc")}))
print((OUT / (PREFIX + '.log')).read_text(encoding="utf-8")[-4500:])
raise SystemExit(completed.returncode)
