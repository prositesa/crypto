"""Record final R12 owned-file hashes; do not run product code or checks."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[3]
evidence = Path(__file__).resolve().parent
paths = (
    "src/trader/admin/ctl/risk.py",
    "src/trader/admin/ctl/risk_wiring.py",
    "src/trader/admin/ctl/risk_render.py",
    "src/trader/risk/engine.py",
    "src/trader/risk/inputs.py",
    "tests/unit/ctl/risk_support.py",
    "tests/unit/ctl/test_risk_command.py",
    "tests/unit/risk/test_offline_preview.py",
    "tests/integration/risk/data/intent_btc_long.json",
    "tests/integration/risk/data/intent_tradfi_long.json",
    "tests/integration/risk/data/intent_coinm_long.json",
    "tests/integration/risk/data/book_four_longs.json",
)
static = {
    "ruff_check": {"exit_code": 0, "terminal_output": "All checks passed!", "files": 8},
    "ruff_format_check": {"exit_code": 0, "terminal_output": "8 files already formatted", "files": 8},
    "mypy": {"exit_code": 0, "terminal_output": "Success: no issues found in 8 source files", "files": 8},
    "host_notice": "PowerShell reports InitializeDefaultDrives FileSystem provider failure before tools; every tool nevertheless terminates with exit 0.",
}
(evidence / "final-static-results.json").write_text(json.dumps(static, indent=2) + "\n", encoding="utf-8")
manifest = {
    "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
    "canonical_root": str(root),
    "source_frozen": True,
    "files": [{"path": path, "sha256": hashlib.sha256((root / path).read_bytes()).hexdigest(), "bytes": (root / path).stat().st_size} for path in paths],
    "checks": {
        "static": "final-static-results.json",
        "offline_preview": "18 distinct prior Windows passes plus 2 added boundary cases passed; prior 18 not repeated",
        "paper_native": {"exit_code": 0, "result": "APPROVED", "evidence": "native-command-probe-windows-measured-last.txt"},
        "remaining_native": {"result": "SIMULATION approval; four-position native book expected refusal; production missing-data expected refusal", "evidence": "remaining-native-checks-windows.txt"},
        "canonical_linux": "PENDING parent immutable-snapshot acceptance; cache probes are not a replacement",
    },
    "production_gaps_open": ["rolling 24h quote volume unavailable", "last trade price unavailable", "independent funding pair unavailable"],
    "failed_calibration": "Preserved RED evidence; initial CALC_FAILURE/LIQUIDITY_UNKNOWN and weight154 are not relabelled green",
}
target = evidence / "final-source-manifest.json"
target.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(target)
print("SHA256", hashlib.sha256(target.read_bytes()).hexdigest())
print("OWNED_FILES", len(paths))
