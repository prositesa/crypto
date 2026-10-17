"""Scratch (task L2): shrink the transition ledger by the L2 entries; move test_ar_vp01 to L3."""

import json
import sys
from pathlib import Path

LEDGER = Path("scripts/linux_ledger.json")
text = LEDGER.read_text(encoding="utf-8")
document = json.loads(text)
for ascii_only in (True, False):
    if json.dumps(document, indent=1, ensure_ascii=ascii_only) + "\n" == text:
        break
else:
    sys.exit("the ledger is not in json.dumps(indent=1) form; edit it by hand")

AR_VP01 = (
    "tests/unit/store/test_ar_vp01.py::"
    "test_ar_vp01_the_store_reader_refuses_before_the_engine_acts"
)
AR_VP01_REASON = (
    "after L2 the volume check passes on the ext4 basetemp (mountinfo) and the file identity "
    "checks pass; Store.open_writer now stops at WriterLock.acquire, which is still the Windows "
    "lock (PLATFORM_UNSUPPORTED). L3 ports the lock to fcntl.flock"
)
pytest_rows = []
for row in document["pytest"]:
    if row["owner"] != "L2":
        pytest_rows.append(row)
    elif row["id"] == AR_VP01:
        pytest_rows.append({**row, "owner": "L3", "reason": AR_VP01_REASON})
removed_pytest = len(document["pytest"]) - len(pytest_rows) + 0
document["pytest"] = pytest_rows
mypy_rows = [row for row in document["mypy"] if row["owner"] != "L2"]
removed_mypy = len(document["mypy"]) - len(mypy_rows)
document["mypy"] = mypy_rows
assert all(row["owner"] != "L2" for row in document["skips"])
document.setdefault("changes", []).append(
    "L2 (2026-10-15): removed the L2 entries (the two collection errors of "
    "test_database_aliases.py and test_database_names.py in both legs, 7 mypy entries of the "
    "Windows identity and volume code and tests); test_ar_vp01's store reader test (both legs) "
    "moved to L3 with the reason above, because it opens a writer and the writer lock is L3's"
)
out = json.dumps(document, indent=1, ensure_ascii=ascii_only) + "\n"
LEDGER.write_bytes(out.encode("utf-8"))
print(f"pytest rows {len(pytest_rows)} (removed {removed_pytest}), mypy rows {len(mypy_rows)} "
      f"(removed {removed_mypy}), ascii {ascii_only}")
