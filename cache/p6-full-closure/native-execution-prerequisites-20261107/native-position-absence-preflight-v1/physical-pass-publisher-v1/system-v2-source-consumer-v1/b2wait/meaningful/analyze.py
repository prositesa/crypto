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
assert receipt["before"]["head"] == receipt["after"]["head"] == "e310158d141d7ff579f44d5ee35778ea70390168"
lines = raw.decode("utf-8").splitlines()
prefix = "SOURCE_B2_PUBLICATION_DIAG "
found = [line[len(prefix):] for line in lines if line.startswith(prefix)]
assert len(found) == 1, len(found)
meta = json.loads(found[0])
assert meta["retired"] is True
assert meta["event_columns"] == ["original_code", "phase", "source_line", "detail", "elapsed_ns"]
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
result = {
    "grade": "ACTUAL_PHASE_TIMING_ONLY_NO_PRODUCT_CAUSE_INFERRED" if not meta["overflow"] else "OVERFLOW_UNKNOWN",
    "source_head": receipt["before"]["head"],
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
print(json.dumps(result, indent=2))
print("RESULT_SHA", hashlib.sha256((q / "RESULT.json").read_bytes()).hexdigest())
