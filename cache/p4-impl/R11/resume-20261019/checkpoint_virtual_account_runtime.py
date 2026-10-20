"""Save actual finite genesis results in the SAME handoff and shared notes."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
hf = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
proof = HERE / "virtual-account-root-runtime-evidence.json"
assert hashlib.sha256(proof.read_bytes()).hexdigest() == "7ba0e2e5c85a428fd393b7c71eaa2d4695f33a5e94447e7a89484d7a2f3ce1b9"
result = json.loads(proof.read_bytes())
assert result["all940_before_after_current_exact"]
assert result["legs"]["windows"]["passed"] == 342 and result["legs"]["linux"]["passed"] == 379
prior = json.loads((HERE / "shared-memory-inplace-virtual-account-implementation-wip.json").read_bytes())
before, old_updater = hf.read_bytes(), updater.read_bytes()
assert hashlib.sha256(old_updater).hexdigest() == prior["updater_sha256"]
history = HERE / "virtual-account-runtime-checkpoint-before"
history.mkdir(exist_ok=False)
(history / "HANDOFF.md").write_bytes(before)
(history / "update_memory.py").write_bytes(old_updater)
now = datetime.now(UTC).isoformat()
note = f"""- ACTIVE SAME R11 VirtualAccount finite runtime checkpoint {now}; win-naji/main/Codex01a15413.
  Source5/test4 implementation and static/read review closed; actual corrected
  Windows342PASS99.75s (1 exact old Proactor deselection) and Linux379PASS135.96s,
  zeroFAIL/ERROR/SKIP. Linux adds31 actual nativefactory cases,5architecture checks
  and the1 old Win debt case; exact342 shared IDs+37 Linux extras proved.
  First attempts remain INFRA/RED with0 functional cases: unused hubrig AUX was
  wrongly required at collection. Original raw packets/681+5e0 wrappers/reviews
  preserved. Cache-only repair removed that unused AUX/pin ONLY; source5/test4
  unchanged. Corrected helpers66e4/0c7e, review1380, second940freeze84536828
  receipt8bc42d50. Actual root evidence7ba0e2e5: all940 before/after/current EXACT
  at its timestamp,930 protected inputs,48/59 external pins and35/43 actual source
  origins+5 actual auxiliaries. Owned Linux image/PTH/UID1000/Cmd/mounts/stopped
  PID0/noOOM/exit0/exactID cleanup verified. Reader's own old-label assumption
  failure is preserved separately; fixed reader uses exact pinned helper LABEL,
  without test rerun or product change. Baseline constructor reentry RED is now
  covered by actual failfast/noreset tests on both OS. Whole old finance AST/CAS
  and41other clock function bytes remain exact under declared changes.
  Ready finite code9+thisHANDOFF commit and normalSYNC/publication; this is NOT
  fullR11 acceptance. NEXT publish exact source/evidence/SAME2 memory, then claim
  the next4source+newtest actual native risk-instrument read hook on sameRoot.
  That next API remains CACHE ONLY pending final root/peer adoption; it keeps
  original HOST_UTC_UNMAPPED and real distinct read/budget, not a donated DTO.
  Guard/day/rest/HWM/settlement/outcome lifecycle, effectiveconfig/qualityUTC,
  full69 incl18P/preludes/compiler/mandatoryENTRY/recheck/durability/gate+mutations
  remain unfinished. No routerdeploy/newLIVE authority. Same claim stays ACTIVE;
  continue until actual user cap, with existing Claude memory files only.

"""
text = before.decode("utf-8").replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "NativeMarketSource95d88a46 PUBLISHED223/223exact. ACTIVE VirtualAccount5source staticGREEN,4newtest firststaticsRED being repaired; no functional genesis run yet. Same claim fa4be53e; noENTRY/fullR11acceptance."
new = "ACTIVE R11 VirtualAccount finite5source/4test GREEN Windows342/Linux379; original0caseINFRA retained,940exact/7ba0e2e5. Ready commit/SYNC/publication then nativeinstrument4source claim. NoENTRY/fullR11acceptance."
assert text.count(old) == 1
text = text.replace(old, new, 1)
updated = old_updater.decode("utf-8")
point = updated.index("CURRENT ")
updated = updated[:point] + "CURRENT " + now + " ACTIVE SAME R11 genesis finite runtime GREEN; publication next.\n" + note + updated[point:]
assert hf.read_bytes() == before and updater.read_bytes() == old_updater
hf.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode("utf-8"))
updater.write_bytes(updated.encode("utf-8"))
print(json.dumps({"utc": now, "windows_passed": 342, "linux_passed": 379, "phase_acceptance": False}))
