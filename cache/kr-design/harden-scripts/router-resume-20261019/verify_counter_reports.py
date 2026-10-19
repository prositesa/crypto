"""Validate the two real current-process ten-minute reports without rereading the router."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
path = HERE / "split-work/runtime/report-counter-interval-2.json"
raw = path.read_bytes()
snapshot = json.loads(raw)
assert snapshot["evaluation"]["current_and_requested_interval_pass"] is True
assert snapshot["evaluation"]["interval"]["seconds"] >= 1200
reports = {}
for worker, data in snapshot["workers"].items():
    rows = data["log"]["current_process_traffic"]
    assert len(rows) >= 2, worker
    assert all(row["span_s"] >= 600 and row["frames_per_s"] > 0 and row["kb_per_s"] > 0
               and row["top_rows"] > 0 and not row["paused"] for row in rows)
    assert all(first["at"] < second["at"] for first, second in zip(rows, rows[1:]))
    reports[worker] = rows
result = {"snapshot": str(path.relative_to(HERE)), "snapshot_sha256": hashlib.sha256(raw).hexdigest(),
          "scope": "live counter rates in two actual current-PID windows, not lag/24h acceptance",
          "all_five_workers_two_nonzero_reports": len(reports) == 5,
          "live_lag_acceptance": "RED retained in full ledger; bounded snapshot alone not authoritative",
          "reports": reports}
target = HERE / "report-counter-live-two-windows.json"
with target.open("x", encoding="utf-8") as f:
    json.dump(result, f, indent=2)
print(json.dumps({"all_five_workers_two_nonzero_reports": result["all_five_workers_two_nonzero_reports"],
                  "frames_per_s": {worker: [r["frames_per_s"] for r in rows] for worker, rows in reports.items()}}))
