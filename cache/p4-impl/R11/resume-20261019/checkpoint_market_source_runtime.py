"""Publish honest finite-component status to the existing handoff and memory updater."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

evidence_path = HERE / "market-source-root-runtime-evidence.json"
assert sha(evidence_path.read_bytes()) == "ee8fae5ec37baad0a7d6a6a8559152dfa008d5194fb7114c1dc5746256ba1238"
evidence = json.loads(evidence_path.read_bytes())
assert evidence["all933_before_after_current_exact"] and not evidence["phase_acceptance"]
freeze = json.loads(Path(evidence["final_freeze"]["path"]).read_bytes())
assert {p: sha((ROOT / p).read_bytes()) for p in freeze["canonical_hashes_before"]} == freeze["canonical_hashes_before"]
handoff = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before, before_updater = handoff.read_bytes(), updater.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-market-source-runtime-repair-claim.json").read_bytes())
assert sha(before_updater) == prior["updater_sha256"]
now = datetime.now(UTC).isoformat()
note = f"""- ACTIVE R11 native-market component checkpoint {now}; SAME win-naji/main/Codex01a15413.
  Implemented15source/17test, final source15 equal first-runtime originals, native
  exact producers and source closures on SAME repository; no alternate ledger/backend.
  Actual first Windows822=818PASS4FAIL/1knownOSdeselected and Linux2895=2891PASS4FAIL
  remain RED and preserved. Actual three-file test repairs after claim/e30382be/SYNC
  and rootadoptione2b175a0: duplicateflag+exactreceipt, realcanary-beforepoll, oldRoot
  arity7 with exact latestmarketidentity (173oldassertions retained,174current).
  Changedtest staticsPASS; independent repaired32 review82b029c7 and freezer95aae6d9.
  SECOND freezee7f85c95:933canonical/900protected unchanged,32reviewed,30Win/31Linuxpins.
  Actual ONLY three complete affected modules rechecked: Windows148PASS20.87s;
  Linux148PASS27.70s,0FAIL/ERROR/SKIP/deselection on both. Same148caseIDs, same4old
  failures nowPASS. Linux fixed3.14.8 image/read-only source+PTH, ownedcleanup0;
  all933before/after/current exact. Root actual rawread evidenceee8fae5e.
  Joined finite uniquecoverage Windows822/Linux2895; this is NOT a fresh full run
  and original broad reports stay RED. Old12 migratedsupport/tests347definitions/
  904assertions AST-exact after only writerkeywords; old typo447/1004 is superseded.
  SOURCE LIMITS unchanged: originalqualityUTC/RESThostUTC remain unmapped, schedule
  SESSION child and genuine interleavings may keep scopes closed until later actual
  native transition; no recapture/retry, getters cannot renew historical evidence.
  Ready to commit/publish this prerequisite; R11 stays ACTIVE. NEXT continue smallest
  common nonlive VirtualAccount/financial-source owner on sameRoot, with native
  config/genesis/time ownership, independent E_mark/E_v histories and fullH1 once.
  Plans/audits only for that next step; no code yet. Current applicationENTRY,
  complete69 incl18P/preludes/compiler/temporal/recheck/outcomes/durability/fullgate
  and mutations remain incomplete. Prior clock-hook CA/entry/Vault and countcompat
  debts retained. No routerdeploy/newLIVE authority. Continue until actual user cap.

"""
text = before.decode("utf-8").replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "ACTIVEnativeMarketSource15source/17test FIRSTWindows+LinuxRED4samefixtures; claimnarrowclocktestcarry+2newtestfixes, noSOURCEchanges/noENTRYauthority."
new = "NATIVEMarketSource15source/17test implemented/sourceclosed; originalWindows818PASS4FAIL/Linux2891PASS4FAIL preserved, narrow3modules148PASS/OS after3testrepairs,933exact/rootee8, finitejoined822Win/2895Linuxcoverage; noENTRY/fullR11acceptance."
assert text.count(old) == 1
text = text.replace(old, new, 1)
folder = HERE / "market-source-runtime-checkpoint-history"
folder.mkdir(exist_ok=False)
(folder / "HANDOFF.before.md").write_bytes(before)
(folder / "update_memory.before.py").write_bytes(before_updater)
updater_text = before_updater.decode("utf-8")
point = updater_text.index("CURRENT ")
assert handoff.read_bytes() == before and updater.read_bytes() == before_updater
handoff.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode("utf-8"))
updater.write_bytes((updater_text[:point] + "CURRENT " + now + " ACTIVE native-market component evidence; supersedes prior pending status.\n" + note + updater_text[point:]).encode("utf-8"))
print(json.dumps({"updated": "SAME HANDOFF/board and existing memory updater", "phase_acceptance": False, "continued_task": "R11"}))
