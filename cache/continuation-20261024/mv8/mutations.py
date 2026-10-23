"""Four named MV8 controls, each temporary mutation restored byte-for-byte."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-mv8-public")
OUT = Path(__file__).resolve().parent
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
BASE = "tests/unit/adapters/okx/test_public_reads.py::"
CASES = (
    ("M8-1", "parse_market.py", "decimal_value(row[1], where)",
     'decimal_value(row[1], where) * Decimal("0.01")',
     "test_book_contract_sizes_candles_confirmation_and_trade_order_are_not_lost"),
    ("M8-2", "parse_instruments.py",
     'if row.get(field, "SWAP" if field == "instType" else None) != word:',
     'if field != "ruleType" and row.get(field, "SWAP" if field == "instType" else None) != word:',
     "test_full_rules_projection_admits_exactly_485_and_preserves_unknown_families"),
    ("M8-3", "settings.py", 'PRODUCTION_STREAM_ORIGIN: Final = "wss://ws.okx.com:443"',
     'PRODUCTION_STREAM_ORIGIN: Final = "wss://ws.okx.com:8443"',
     "test_settings_pin_443_public_business_and_finite_native_deadlines"),
    ("M8-4", "parse_market.py", "return self.next_funding_time_ms - self.funding_time_ms",
     "return 28_800_000", "test_funding_any_retains_variable_intervals_and_counts_non_swap_refusals"),
)
env = os.environ.copy()
env["PYTHONPATH"] = f"{ROOT / 'src'};{ROOT}"
results = []
for mutation, filename, before, after, test in CASES:
    path = ROOT / "src/trader/adapters/okx" / filename
    original = path.read_bytes()
    source = original.decode("utf-8")
    assert source.count(before) == 1, (mutation, source.count(before))
    xml_path = OUT / f"{mutation}.xml"
    try:
        path.write_text(source.replace(before, after), encoding="utf-8", newline="\n")
        with (OUT / f"{mutation}.log").open("w", encoding="utf-8") as log:
            process = subprocess.run([PYTHON, "-m", "pytest", BASE + test, "-q",
                                      f"--junitxml={xml_path}"], cwd=ROOT, env=env,
                                     stdout=log, stderr=subprocess.STDOUT, timeout=90, check=False)
    finally:
        path.write_bytes(original)
    suites = ET.parse(xml_path).getroot()
    cases = list(suites.iter("testcase"))
    failures = sum(len(case.findall("failure")) for case in cases)
    errors = sum(len(case.findall("error")) for case in cases)
    restored = path.read_bytes() == original
    results.append({"mutation": mutation, "node": BASE + test, "returncode": process.returncode,
                    "tests": len(cases), "failures": failures, "errors": errors,
                    "killed": process.returncode == 1 and failures == 1 and errors == 0,
                    "restored": restored, "original_sha256": hashlib.sha256(original).hexdigest()})
    assert restored
(OUT / "mutations.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
print(json.dumps(results, indent=2))
assert all(row["killed"] and row["restored"] for row in results)
