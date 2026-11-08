from __future__ import annotations

import collections
import hashlib
import json
from pathlib import Path
import shutil
import sys

raw_path, receipt_path = map(Path, sys.argv[1:3])
q = Path(__file__).parent / "result"
q.mkdir(exist_ok=True)
raw, receipt_bytes = raw_path.read_bytes(), receipt_path.read_bytes()
receipt = json.loads(receipt_bytes.decode("utf-8"))
assert receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert receipt["before"]["head"] == receipt["after"]["head"] == "1aff5eb8ef40caef3780949f87d6a3ff6892a88e"
lines = raw.decode("utf-8").splitlines()
prefix = "SOURCE_B2_PUBLICATION_DIAG "
found = [line[len(prefix):] for line in lines if line.startswith(prefix)]
assert len(found) == 1, len(found)
meta = json.loads(found[0])
assert meta["retired"] is True
assert meta["event_columns"] == ["original_code", "phase", "source_line", "detail", "elapsed_ns"]
proposal = json.loads((Path(__file__).parent / "PROPOSAL.json").read_text(encoding="utf-8"))
assert len(meta["leaf_identities"]) == 8
assert len(meta["library_identities"]) == 2
assert meta["leaf_bounds"] == {"threads": 8, "depth": 128, "keys": 30}
assert meta["leaf_scope"] == "Library metrics ONLY inside original_recon_bytes on that actual thread"
expected_libraries = {(item["owner"] + "." + item["node"]): item["file_sha256"] for item in proposal["library2_metadata_only"]}
for item in meta["library_identities"]:
    assert item["qualname"] in expected_libraries
    assert item["file_sha256"] == expected_libraries[item["qualname"]]
rows = meta["leaf_aggregates"]
assert len(rows) <= 30
assert len({(item["label"], item["thread_index"]) for item in rows}) == len(rows)
for item in rows:
    assert 0 <= item["thread_index"] < 8
    assert item["role"] in {"LOOP", "WRITER", "WORKER"}
    assert item["calls"] > 0 and item["inclusive_ns"] >= item["max_ns"] >= 0
    assert 0 <= item["unwinds"] <= item["calls"]
events = meta["events"]
assert len(events) <= 1024
assert all(len(event) == 5 and type(event[4]) is int and event[4] >= 0 for event in events)
assert all(first[4] <= second[4] for first, second in zip(events, events[1:]))
counts = collections.Counter((event[0], event[1]) for event in events)
assert all(event[1] == "UNWIND" for event in events if event[0] in {"WRITER_CALL", "WRITER_WORK"})
labels = tuple(dict.fromkeys(event[0] for event in events))
spans = {}
for label in labels:
    selected = [event for event in events if event[0] == label]
    starts = [event for event in selected if event[1] == "START_OR_RESUME"]
    returns = [event for event in selected if event[1] == "RETURN"]
    spans[label] = {
        "first_ms": selected[0][4] / 1_000_000,
        "last_ms": selected[-1][4] / 1_000_000,
        "event_count": len(selected),
        "start_or_resume_count": len(starts),
        "return_count": len(returns),
        "first_start_to_last_return_ms": None if not starts or not returns else (returns[-1][4] - starts[0][4]) / 1_000_000,
        "limit": "Repeated/shared helpers cannot be attributed to one owner/call from this aggregate alone; coroutine spans include await time."
    }
result_lines = [line.split("LINUX-GATE-RESULT ", 1)[1] for line in lines if line.startswith("LINUX-GATE-RESULT ")]
assert len(result_lines) == 1
native = json.loads(result_lines[0]); assert native["complete"] is True
report = native["steps"]["pytest-A"]["report"]
for source, name in ((raw_path, "RAW.log"), (receipt_path, "RCPT.json")):
    target = q / name
    if target.exists(): assert target.read_bytes() == source.read_bytes()
    else: shutil.copyfile(source, target)
leaf_unknown = meta["leaf_overflow"] or meta["leaf_incomplete"]
leaf_summary = [{
    "label": row["label"], "thread_index": row["thread_index"], "role": row["role"],
    "calls": row["calls"], "inclusive_ms": row["inclusive_ns"] / 1_000_000,
    "max_ms": row["max_ns"] / 1_000_000, "unwinds": row["unwinds"]
} for row in rows]
result = {
    "grade": "ACTUAL_PHASE_TIMING_ONLY_NO_PRODUCT_CAUSE_INFERRED" if not meta["overflow"] else "OVERFLOW_UNKNOWN",
    "source_head": receipt["before"]["head"],
    "leaf_grade": "UNKNOWN" if leaf_unknown else "ACTUAL_SOURCE_SCOPED_LEAF_COUNTS_AND_INCLUSIVE_TIMES_ONLY",
    "leaf_metrics": leaf_summary,
    "leaf_library_installed_source_hashes_match_preflight": True,
    "leaf_limits": "Nested inclusive times NOT additive. No cache/fix, readiness, policy or phase acceptance inferred.",
    "identity": receipt["identity"],
    "native_outcomes": report["outcomes"],
    "event_count": len(events),
    "overflow": meta["overflow"],
    "metadata_after_original_recon_full_exit": {key: value for key, value in meta.items() if key != "events"},
    "phase_counts": [{"code": key[0], "event": key[1], "count": value} for key, value in counts.most_common()],
    "phase_spans": spans,
    "raw_sha256": hashlib.sha256(raw).hexdigest(),
    "receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
    "limits": "No causality from after-retirement success metadata. Original product Clock/30-second setting unchanged. Native physical/default/phase acceptance remains OPEN."
}
(q / "EVENTS.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
(q / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: value for key, value in result.items() if key not in {"metadata_after_original_recon_full_exit", "phase_counts", "phase_spans"}}, indent=2))
print("RESULT_SHA", hashlib.sha256((q / "RESULT.json").read_bytes()).hexdigest())
