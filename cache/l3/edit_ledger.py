import json
from pathlib import Path

path = Path("C:/Users/NSDAA/CRYPTO/scripts/linux_ledger.json")
raw = path.read_text(encoding="utf-8")
document = json.loads(raw)
assert json.dumps(document, indent=1) + "\n" == raw, "the ledger is not in the expected layout"

before = {name: len(document[name]) for name in ("pytest", "mypy", "skips")}
removed = {name: [e for e in document[name] if e["owner"] == "L3"] for name in before}
for name in before:
    document[name] = [e for e in document[name] if e["owner"] != "L3"]
document["changes"].append(
    "L3 (2026-10-15): removed every L3 entry: 10 pytest entries (test_ar_vp01's store reader test,"
    " test_hypothesis seeds 1 and 2, the collection errors of test_fail_closed_paths.py,"
    " test_faults_inprocess.py and test_writer_lock.py; each in both legs), 12 mypy entries of"
    " the msvcrt writer lock and the WinDLL process fixtures, and the skip entry 'the writer lock"
    " and volume checks are Windows-only (Step 1b)' (ceiling 175, now 0: the windows_only marker"
    " is gone from every store module). The writer lock is fcntl.flock on the sibling sidecar;"
    " the helper processes are signalled and awaited through a pidfd; the nested seeded run of"
    " test_hypothesis.py now keeps its basetemp under the outer tmp_path (pytest's default /tmp"
    " is the runner's overlay root, which the Store rightly refuses)"
)
path.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8", newline="\n")
print(before, {name: len(rows) for name, rows in removed.items()})
print({name: len(document[name]) for name in before})
