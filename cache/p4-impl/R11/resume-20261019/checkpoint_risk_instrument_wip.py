"""Update the SAME work board/memory updater with honest active implementation."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
adopt = json.loads((HERE / "risk-instrument-root-adoption.json").read_bytes())
hf = ROOT / "docs/HANDOFF.md"
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before, old_updater = hf.read_bytes(), updater.read_bytes()
assert hashlib.sha256(before).hexdigest() == adopt["handoff_sha256"]
assert hashlib.sha256(old_updater).hexdigest() == adopt["updater_sha256"]
static = HERE / "risk-instrument-root-statics-693a54c99ec84bc8844b5c3e8e9d9226/result.json"
proof = json.loads(static.read_bytes())
assert proof["all_passed"] and proof["source_unchanged"]
for name, digest in proof["paths"].items():
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
folder = HERE / "risk-instrument-wip-checkpoint-before"
folder.mkdir(exist_ok=False)
(folder / "HANDOFF.md").write_bytes(before)
(folder / "update_memory.py").write_bytes(old_updater)
now = datetime.now(UTC).isoformat()
note = f"""- ACTIVE SAME R11 native risk-instrument implementation {now}; win-naji/main/Codex01a15413.
  Claim49586e67 committed/pushed normalSYNC0 and actual rootadoptiond058d801
  preceded all new product/test edits. VirtualAccount4a21c60c publication269/269
  exact e5125e1d verified incl SAME2 notes; actual342Win/379Linux finiteGREEN
  and original0caseINFRA remain separate retained evidence.
  Root2 source implemented: domainff22f47d/risked9fce77; Ruff/checkformat/strict
  mypy GREEN693a54c9. Firstformat-onlyREDbfe5 retained. Whole old AST exact
  after declared new leaf/map/protocol/finalOFFLOCK additions, plus34+14 other
  old function bytes exact a7b5e93e; Root7/publicFrame/finance/genesis9 unchanged.
  Native2 source and newtest1 written, OWNERS STILL REVIEWING/REPAIRING; first
  syntaxvalid sourcea869/c71 and testdd0f preserved, real static REDs retained
  (native05af/test2bee etc). No native-risk functional execution yet.
  Review fixes: actual active risk-invocation membership before trusted close,
  strict native venue before projection, ended/substituted terminal cleanup;
  native author now retains concrete read-function identities to catch CLASS
  and instance replacement after callbacks. Newtests use actual parsed reads,
  budget/HTTP/cancel/Root races and delegated finalcopy/candidatealloc controls.
  NEXT finish native2/test1 statics+preservation and independent fullsource
  review, pin final source4/test1 and reviewed runners/freezer, then actual
  bothOS focused runs. Candidate wrappers53/55 external pins,32 production+
  8 genuine imported AUX,941canonical/protected935; case counts UNKNOWN.
  No current InstrumentSource/qualityUTC/fee-config/guard/lifecycle/full69incl
  18P/preludes/compiler/ENTRY/recheck/durability/fullR11gate+mutations accepted.
  No routerdeploy/newLIVE authority. Keep SAME claim active, continue until
  actual user cap; existing shared Claude files only, no new task lane.

"""
text = before.decode("utf-8").replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert text.count(header) == 1
text = text.replace(header, header + note, 1)
old = "ACTIVE SAME R11 nativeRiskInstrument4source/1newtest claim, no new implementation yet; sameRoot/noENTRY/fullR11acceptance."
new = "ACTIVE SAME R11 nativeRiskInstrument4source/1newtest implemented/unverified; root2staticsGREEN, native2/test1 review+statics repairs active, no functionalrunyet; sameRoot/noENTRY/fullR11acceptance."
assert text.count(old) == 1
text = text.replace(old, new, 1)
value = old_updater.decode("utf-8")
point = value.index("CURRENT ")
value = value[:point] + "CURRENT " + now + " ACTIVE SAME R11 native risk-instrument implementation, functional unverified.\n" + note + value[point:]
assert hf.read_bytes() == before and updater.read_bytes() == old_updater
hf.write_bytes(text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode("utf-8"))
updater.write_bytes(value.encode("utf-8"))
print(json.dumps({"same_active_task": True, "functional_runs": 0, "root_source_statics_green": 2,
                  "native_and_test_review_ongoing": True, "requires_same_memory_update_and_sync": True}))
