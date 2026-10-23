"""Mark the round-2 write-up as the record of v2, superseded by v3 (cache tool, round 3).

The four round-2 documents were generated in round 3 by the UNCHANGED round-2 writer
(history/v2/author/write_design_v2.py) while source/ still held v2, then marked here: the original
status is kept as status_when_written, and the documents say where v2 now lives and what
supersedes them. Nothing else in them changes. Usage:

    python -I mark_v2_superseded.py <b7-call-attempt-v1 folder>
"""

import hashlib
import json
import sys
from pathlib import Path

NAMES = ("design-v2.json", "evidence-v2.json", "goldens-v2.json", "review-response-v2.json")
NOTE = {
    "written": "2026-10-23 in round 3, by the unchanged round-2 writer "
    "history/v2/author/write_design_v2.py, before v3 was built (the round-2 documentation step "
    "had been cut off at 22:05: its writer existed but had not run). Only status, "
    "status_when_written, written, v2_now_in and superseded_by were set afterwards "
    "(tools/mark_v2_superseded.py).",
    "v2_now_in": "history/v2/source/ (byte-identical to what source/ held when this was written: "
    "brain_records.py aa2bb9a3..., test_records.py c2495ad4...); the v2 tools are in "
    "history/v2/tools/ and history/v2/author/. Every 'source/' and 'tools/' path inside this "
    "document means those history copies.",
    "superseded_by": "design-v3.json, evidence-v3.json, goldens-v3.json and review-response-v3.json "
    "(round 3, answering the 18 findings of the round-3 review against v2)",
}


def main() -> int:
    root = Path(sys.argv[1])
    for name in NAMES:
        path = root / name
        before = path.read_bytes()
        data = json.loads(before)
        if "status_when_written" in data:
            raise SystemExit(f"{name}: already marked")
        marked = {
            "status": "SUPERSEDED_BY_V3_RECORD_OF_ROUND_2",
            "status_when_written": data["status"],
            **NOTE,
        }
        marked.update({key: value for key, value in data.items() if key != "status"})
        path.write_text(json.dumps(marked, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        after = hashlib.sha256(path.read_bytes()).hexdigest()
        print(name, hashlib.sha256(before).hexdigest(), "->", after)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
