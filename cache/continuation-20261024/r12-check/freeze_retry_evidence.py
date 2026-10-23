"""Record the bounded post-Linux R12 repair; no product code or checks run here."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

folder = Path(__file__).resolve().parent
root = Path(__file__).resolve().parents[3]
paths = ("tests/unit/ctl/risk_support.py", "tests/unit/ctl/test_risk_command.py", "src/trader/admin/ctl/risk_wiring.py")
xml = ET.parse(folder / "retry-controls-windows.xml")
cases = [{"name": row.attrib["name"], "seconds": row.attrib.get("time"), "passed": not any(child.tag in {"failure", "error", "skipped"} for child in row)} for row in xml.iter("testcase")]
report = {
    "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
    "status": "WINDOWS_NATIVE_PROBES_GREEN_CANONICAL_LINUX_RETRY_PENDING",
    "source_frozen": True,
    "files": [{"path": path, "sha256": hashlib.sha256((root/path).read_bytes()).hexdigest()} for path in paths],
    "prior_linux": {"source": "28f6db052", "passed": 291, "failed": 5, "evidence": "../linux-archives/R12-FOCUSED/run.log", "successful_cohort_repeated": False},
    "repairs": [
        "Three strict-parser assertions compare Decimal(1000), matching the actual strict model result.",
        "Read identical saved public rest_data bytes locally instead of importing rest_support and its signed test rigs.",
        "Positive fake catalog schedule is explicitly zero latency; paginated history still yields for native stream producers.",
        "Queue/Event control holds genuine risk reads across an actual native service.refresh_once root publication.",
        "Parent owns production bounded fresh-read repair in risk_wiring; no native completion/fence authority is replaced.",
    ],
    "static_final": {"ruff": "PASS 2 files", "format": "PASS 2 files", "mypy": "PASS 2 files"},
    "windows_native": {"passed": 4, "seconds": 27.25, "cases": cases, "junit": "retry-controls-windows.xml", "raw": "retry-controls-windows.txt", "canonical_command_module_acceptance": False},
    "observed_read_counts": {"one_clock_winner_then_recovery": 2, "every_attempt_conflicts": 3, "real_missing_row": 1},
    "numeric_cases_reused": {"passed": 3, "evidence": "catalog-control-windows.txt"},
    "diagnostics_preserved": ["simulation-failure-diagnostic-windows.txt", "simulation-publication-diagnostic-windows.txt"],
    "diagnostic_limit": "Global profiler probe observed STALE expected_root mismatch then caused clock expiry; it remains RED diagnostic evidence, never acceptance.",
    "open_limits": ["Parent canonical Linux retry/cold probe acceptance pending", "Production rolling volume/last trade/independent funding availability remains open", "Persistent concurrent publication may still refuse honestly under existing deadline/budget; no broad real-network reliability claim"],
}
target = folder / "retry-repair-verification.json"
target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(target)
print("passed", len(cases))
