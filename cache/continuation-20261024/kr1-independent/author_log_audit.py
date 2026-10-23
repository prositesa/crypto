"""Read-only causal audit of first-author evidence; not independent execution credit."""

import json
from pathlib import Path
import re

AUTHOR = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/kr1")
OUT = Path(__file__).resolve().parent
records = json.loads((AUTHOR / "mutations.json").read_text(encoding="utf-8"))
expected = {*(f"K1-{index}" for index in range(1, 17)), *(f"CTX-{index}" for index in range(1, 5))}
assert {row["id"] for row in records} == expected and len(records) == 20
audit = []
for row in records:
    log = (AUTHOR / f"{row['id']}.log").read_text(encoding="utf-8")
    errors = [line.strip() for line in log.splitlines() if re.match(r"^E\s+", line)]
    errors = list(dict.fromkeys(errors))
    assertion = any("AssertionError" in line or re.match(r"E\s+assert", line) for line in errors)
    numeric_trap = any("decimal.Inexact" in line for line in errors)
    target_failed = ("FAILED " + row["test"]) in log
    imports_ok = not any(token in log for token in ("ERROR collecting", "ModuleNotFoundError:", "ImportError:"))
    causal = assertion if row["id"].startswith("K1-") else numeric_trap
    assert row["exit_code"] == 1 and target_failed and imports_ok and causal, row["id"]
    audit.append({"id": row["id"], "target": row["test"], "target_failure_present": target_failed,
                  "no_import_or_collection_failure": imports_ok,
                  "causal_kind": "assertion" if assertion else "decimal.Inexact",
                  "sample_diagnostics": errors[:3], "author_source_sha256": row["branch_sha256"]})
report = {"status": "AUTHOR_LOGS_CAUSALLY_CONSISTENT_NOT_SECOND_VERIFICATION",
          "count": len(audit), "records": audit}
(OUT / "author-log-audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps({"status": report["status"], "count": len(audit)}))
