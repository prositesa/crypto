"""Claim the next additive clock prerequisite on SAME HANDOFF before any source edits."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
publication = json.loads((HERE / "stage-a-e2bde7df-publication.json").read_bytes())
assert publication["allExact"] and len(publication["objects"]) == 58
assert publication["referenceHeads"]["main"].startswith("e2bde7df")
expected = {
    "src/trader_domain/clock.py": "d08f4f541cc59dd2812d230ed92651a068f72406e24b9e793a40a1fc2883aa73",
    "src/trader/risk/stage_a.py": "74292709ff7c65cd382823d1b490ff611da029895a77bd2e1b4738df8db342ae",
    "tests/unit/risk/test_stage_a.py": "fc75d2c91af4471cc73fbe1992adb8f5e41e7d1d6969d6c830aab4747e17ba29",
}
for path, digest in expected.items():
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
assert not (ROOT / "src/trader_domain/clock_plan.py").exists()
assert not (ROOT / "tests/unit/clock/test_clock_plan.py").exists()
target = ROOT / "docs/HANDOFF.md"
before = target.read_bytes()
text = before.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
note = """- CLAIM ~22:32UTC, SAME win-naji/main/Codex session01a15413, SAME active R11.
  StageA checkpoint e2bde7df selective58/58 EXACT at main e2bde7df/sync-state
  b51e22a7, includes actual SAME2Claude notes and final independent review
  2c54fdc0/eb354586. Root actual57Windows/60Linux evidence de97b404 retained;
  root-only HANDOFF edit followed exact913-current readback. No repeat tests.

  Exact next source ownership AFTER THIS CLAIM COMMIT+SYNC AND final API review:
  router_tests ONLY src/trader_domain/clock.py (additive ClockBracketRead plus
  concrete SystemClock.read_bracket; all existing definitions unchanged) and
  NEW src/trader_domain/clock_plan.py. recorder_review ONLY NEW
  tests/unit/clock/test_clock_plan.py. venues_review read/cache independent;
  root integration/docs/SAME memory/Git/sync/checks. All StageA/cash/other old
  clock tests remain FROZEN. No source or runtime until final finite proposal
  root/peer approval. This is an additive mathematical prerequisite, no ENTRY
  permission or change to actual venue operating clock rule.

  Compile actual original snapshot/reference bracket outside publication lock;
  preserve selected slot/full ordered health reason component and explicit
  consumed dependency. If usable set is consumed, preserve reference exact
  membership across reference/final brackets, not final stability alone. Final
  supplied M0/U/M1 check uses bounded scalar integer rows only, no projector,
  estimator, float conversion, codec, provider or graph validation. Precompute
  ONLY actual consumed float branches: unconsumed huge-int branches must not
  newly overflow. CurrentU+offset, exact p0/Q/>Q/inclusive edges, conservative
  upper uncertainty ceiling and trusted concrete read order remain required.
  No new financial/clock threshold or bigint/drift/latency cap. Direct plan
  DTO remains untrusted; future owner keeps/revalidates exact compile lineage.

  Existing source-owner v4 remains design only; actual coupled producer hooks,
  complete69 temporal+actual18preludes/compiler, per-venue entry-health bridge,
  engine/recheck/lifecycle/durability/fullR11gate+mutations still incomplete.
  Full coverage map is read/cache preparation by recorder_review. Count-version
  compatibility/router debts unchanged. User continuous-until-cap ACTIVE;
  same checkout/task/Claude memory. No new lane or approval question.

"""
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "StageA/oldclock+9cashfilesFROZEN; NEXT sameclaim actualgoverningowner/complete69temporal+18preludes read/cache preparation; no ENTRYauthority."
new = "StageA/9cash/oldclockdefs FROZEN; CLAIMnext additiveclock.py readprimitive+NEWclock_plan.py (router) and NEWtest_clock_plan.py(recorder) AFTERclaimsync+APIreview; venuespeer; no ENTRYauthority. Actualowner/complete69temporal+18preludes preparation continues."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
assert target.read_bytes() == before
target.write_bytes(plain.replace("\n", newline).encode("utf-8"))
print("Claim written to existing HANDOFF; source edits still waiting for commit+sync+API review")
