"""After both retained first legs finish, claim the one added clock regression path."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FREEZE = HERE / "market-source-runtime-freeze-2615af67de1243f49b993cf5438f5403/receipt.json"
LINUX = HERE / "market-source-values-import-recheck-linux-62a93cc48cd1433fa1fe921f629cbc5a"
WINDOWS = HERE / "market-source-values-windows-a990d15eed5d4e2ab3eb58b144294217"
ADDED = "tests/unit/risk/test_owned_clock_source.py"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def failure_ids(folder: Path) -> set[str]:
    return {
        case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
        for case in ET.parse(folder / "tests.xml").iter("testcase")
        if any(child.tag in ("failure", "error") for child in case)
    }


linux = json.loads((LINUX / "receipt.json").read_bytes())
windows = json.loads((WINDOWS / "receipt.json").read_bytes())
freeze = json.loads(FREEZE.read_bytes())
assert linux["watched_count"] == 933 and linux["files_unchanged"]
assert linux["error"] is None and linux["result"]["identities_complete"]
assert linux["result"]["cleanup"]["exit"] == 0
assert linux["hashes_before"] == linux["hashes_after"] == freeze["canonical_hashes_before"]
assert windows["unchanged"] and windows["counts"] == {"tests": 822, "failures": 4, "errors": 0, "skipped": 0}
counts = linux["result"]["junit_counts"]
assert counts["failures"] == 4 and counts["errors"] == counts["skipped"] == 0
assert failure_ids(LINUX) == failure_ids(WINDOWS) and len(failure_ids(LINUX)) == 4
current = {name: sha((ROOT / name).read_bytes()) for name in freeze["canonical_hashes_before"]}
assert current == freeze["canonical_hashes_before"], "canonical inputs changed before repair claim"
adoption = json.loads((HERE / "market-source-root-adoption.json").read_bytes())
scope = adoption["scope"]
assert len(scope["source_paths"]) == 15 and len(scope["test_paths"]) == 16
assert ADDED not in scope["test_paths"]
scope["test_paths"].append(ADDED)
assert len(scope["test_paths"]) == 17
scope["runtime_repair_ownership"] = {
    "root": [ADDED],
    "recorder_review": [
        "tests/unit/risk/test_market_source.py",
        "tests/unit/marketdata/test_owned_source_values.py",
    ],
    "remaining_source_and_test_paths": "unchanged; prior claim ownership retained",
}
handoff = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before, before_updater = handoff.read_bytes(), updater.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-market-source-preruntime.json").read_bytes())
assert sha(before_updater) == prior["updater_sha256"]
text = before.decode("utf-8").replace("\r\n", "\n")
now = datetime.now(UTC).isoformat()
note = f"""- ACTIVE first-runtime repair claim {now}; SAME win-naji/main/Codex01a15413.
  Windows822=818PASS/4FAIL/0ERROR/0SKIP with1 exact prior OS deselection;
  Linux{counts['tests']}={counts['tests']-4}PASS/4FAIL/0ERROR/0SKIP, no deselection.
  Original full REDs/actual case IDs/imports/pins stay untouched. Full933 Linux
  before/after exactly equals reviewedfreeze2615af67; protected901 paths unchanged.
  Actual failures are test integration/fixture issues: duplicate flag differs by
  design, native standby needs its real canary/prepare before poll, and two old
  Root-allocation parameters still expect6 arguments although market makes7.
  CLAIM expands SAME task to15source/17test: root owns added existing
  tests/unit/risk/test_owned_clock_source.py, recorder owns its earlier16.
  Preserve d79a829a before any edit; narrow Root7 assertion adds exact latest
  market identity, with all oldAST unchanged after only the declared reversal.
  Recorder's two existing new tests get actual flag/receipt and native canary
  order fixes, without changing product behavior, authority or prior RED evidence.
  No source edits are planned; source15 remain final0ef7 plusroot3. NEXT commit
  this claim, normalSYNC, rootadopt, apply reviewed3test repairs, statics/refreeze,
  then ONLY three complete affected modules on both OS with exact fresh pins.
  Earlier unchanged passing cases retain their evidence. No fullR11/ENTRY/deploy.

"""
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "ACTIVEnativeMarketSource15source/16test staticsPASS+source/testreview8a32d409; final0ef7/51eaf ready forroot933freeze+FIRSTfocusedruntime; nofunctionalrun/noENTRYauthority."
new = "ACTIVEnativeMarketSource15source/17test FIRSTWindows+LinuxRED4samefixtures; claimnarrowclocktestcarry+2newtestfixes, noSOURCEchanges/noENTRYauthority."
assert text.count(old) == 1
text = text.replace(old, new, 1)
folder = HERE / "market-source-first-runtime-repair-claim"
folder.mkdir(exist_ok=False)
target = folder / "before" / ADDED
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes((ROOT / ADDED).read_bytes())
(folder / "HANDOFF.before.md").write_bytes(before)
(folder / "update_memory.before.py").write_bytes(before_updater)
assert handoff.read_bytes() == before and updater.read_bytes() == before_updater
handoff.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode("utf-8"))
updater_text = before_updater.decode("utf-8")
point = updater_text.index("CURRENT ")
updater.write_bytes((updater_text[:point] + "CURRENT " + now + " ACTIVE actual first-runtime repairs.\n" + note + updater_text[point:]).encode("utf-8"))
receipt = {"utc":now,"status":"CLAIM_RECORDED_REQUIRES_COMMIT_SYNC_ROOT_ADOPT_BEFORE_TEST_EDITS","scope":scope,"added_path":ADDED,"added_sha256":current[ADDED],"before_hashes":current,"linux_receipt_sha256":sha((LINUX/"receipt.json").read_bytes()),"windows_receipt_sha256":sha((WINDOWS/"receipt.json").read_bytes()),"actual_failure_ids":sorted(failure_ids(LINUX)),"planned_product_edits":False,"phase_acceptance":False}
with (folder / "receipt.json").open("x", encoding="utf-8") as stream:
    json.dump(receipt, stream, indent=2)
print(json.dumps({"claim":str(folder/"receipt.json"),"source":15,"tests":17,"product_edits":False}))
