"""Read immutable actual B failure data only; no product import/test."""

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
ARCHIVE = ROOT / ".cache/integration/run-logs/P6-DEFAULT-H3-4C23-B-20261124.zip"
assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == "a7d711a687e0c3972baac3bd4501970ad434ef4b0ac96d96a460850546dea8b1"
with zipfile.ZipFile(ARCHIVE) as saved:
    summaries = [name for name in saved.namelist() if name.endswith("/summary.json")]
    assert len(summaries) == 1
    summary = json.loads(saved.read(summaries[0]))
    report = summary["steps"]["pytest-B"]["report"]
    matches = [row for row in report["failures"] if "ENC-3" in json.dumps(row)]
    record = {"archive": str(ARCHIVE), "archive_sha256": hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(), "summary_member": summaries[0], "summary_head": summary["head"], "outcomes": report["outcomes"], "ENC_failure_rows": matches}
(OUT / "ACTUAL_ENC_FAILURE.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
