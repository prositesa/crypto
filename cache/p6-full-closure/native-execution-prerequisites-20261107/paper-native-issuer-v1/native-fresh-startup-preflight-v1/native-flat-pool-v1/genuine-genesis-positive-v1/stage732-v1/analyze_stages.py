"""Read ONE actual native stage line; no execution/import of project sources."""

import json
import sys
from pathlib import Path

raw = Path(sys.argv[1])
prefix = "GENESIS-STAGE-DIAGNOSTIC "
lines = [line for line in raw.read_text(encoding="utf-8").splitlines() if line.startswith(prefix)]
assert len(lines) == 1, f"expected one actual stage document, got {len(lines)}"
data = json.loads(lines[0][len(prefix) :])
assert data["grade"] == "BOUNDED_TIMING_DIAGNOSTIC_ONLY", data["grade"]
assert len(data["events"]) <= data["cap"] == 256
pending: dict[tuple[str, str], list[dict[str, str | int]]] = {}
spans = []
for event in data["events"]:
    key = (event["stage"], event["role"])
    if event["event"] == "start":
        pending.setdefault(key, []).append(event)
    else:
        assert event["event"] == "return"
        assert pending.get(key), key
        start = pending[key].pop()
        spans.append(
            {
                "stage": key[0],
                "role": key[1],
                "start_ns": start["elapsed_ns"],
                "end_ns": event["elapsed_ns"],
                "inclusive_ns": event["elapsed_ns"] - start["elapsed_ns"],
            }
        )
cut = [e for e in data["events"] if "cut_mono_ns" in e]
receptions = [e["received_mono_ns"] for e in data["events"] if "received_mono_ns" in e]
assert len(cut) <= 1
result = {
    "raw": str(raw),
    "grade": data["grade"],
    "event_count": len(data["events"]),
    "observer_overhead": data["observer_overhead"],
    "spans_inclusive_do_not_sum_nested": sorted(spans, key=lambda row: row["start_ns"]),
    "open_at_original_failure_or_observer_exit": [e for values in pending.values() for e in values],
    "cut": cut,
    "observed_fixture_receptions": receptions,
    "cut_age_from_last_fixture_reception_ns": cut[0]["cut_mono_ns"] - receptions[-1]
    if cut and receptions
    else None,
    "events": data["events"],
    "limits": "Timing diagnostic only; use original traceback for failed site and physical receipt for commits. No producer remedy/phase/native acceptance inferred.",
}
out = Path(sys.argv[2])
assert not out.exists(), "preserve previous native analysis"
out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
