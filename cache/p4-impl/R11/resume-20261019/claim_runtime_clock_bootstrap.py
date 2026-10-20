"""Claim exactly two additive sources and one test on the existing R11 board."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
api = HERE / "runtime-clock-bootstrap-api-v2.json"
assert sha(api.read_bytes()) == "b3ffb7a18c1e54f143594a7d442ee69937f5b4cd54872bac6b026d5eecf9dfa0"
assert sha((HERE / "runtime-clock-bootstrap-api-v2.md").read_bytes()) == "aa6cae266ec90e1d2687c149dd5942c31e1eddd689bea3b37769e3bc14f0b2d0"
data = json.loads(api.read_bytes())
assert len(data["source_pins"]) == 21
assert all(sha((ROOT / name).read_bytes()) == row["sha256"] for name, row in data["source_pins"].items())
for name in ("src/trader_domain/clock_service.py", "src/trader/admin/ctl/clock_service.py", "tests/unit/ctl/test_clock_service.py"):
    assert not (ROOT / name).exists(), name
publication = json.loads((HERE / "owned-clock-2a7744a2-publication-readback.json").read_bytes())
assert publication["allExact"] and len(publication["objects"]) == 63
now = datetime.now(UTC).isoformat()
note = f"""- CLAIM {now}, SAME win-naji/main/Codex session01a15413; R11 ACTIVE.
  Internal clock component2a7744a2 committed+normalSYNC; selective63/63 EXACT
  main2a7744a2/sync-statefba08be1 includes SAME2Claude notes and actual175Linux/
  171Windows/rawroot7883/finalpeer0bd47e5b. All921 equality belongs to recorded
  pre-HF timestamps. Publication-list helper first wrong test-plan basename
  failed before listwrite; first dependent verifier explicitly0/false retained.
  Exact path corrected/firsthelper preserved, actual63readback then passed;
  owned-clock-publication-list-repair.json records this metadata-only repair.
  No product test rerun or router deployment; latest sync reachable5drift.

  NEXT EXACT OWNERSHIP AFTER THIS CLAIM COMMIT+SYNC and root/peer finiteAPI
  adoption: router_tests ONLY NEW src/trader_domain/clock_service.py and NEW
  src/trader/admin/ctl/clock_service.py; recorder_review ONLY NEW
  tests/unit/ctl/test_clock_service.py. ALL current sources/tests FROZEN;
  venues independent read/cache, rootHF/SAME memory/checks/Git/sync.
  Finitev2b3ffb7a1/aa6cae26 FULLroot read/all21pins exact; initial380d/649d and
  firstv2 bytes retained. No code before adoption. Native factory required
  settings/borrowed transport/Clock/shared budgets/actual states+ledgers;
  creates fixed BINANCE provider/repository/controller, native unsigned client/
  market/ONE MeteredRest+window privately, exposes only after once-bound ready.
  Explicit credentials create a DISTINCT signed client, SAME resource/callback;
  no raw signer mutation, external source/controller/metered donation or lookup.
  L0 enum/report/protocol imports no core; concrete composition in admin avoids
  reverse imports, reuses actual _TimeProbe/RestTimeSource unchanged. Strict
  ORIGINAL complete settings/policy before defaultrepair; detached copies.
  No time/I/O/session/close in construction; caller owns supplied transport.
  Service owns later calibration session/finally cleanup only. One service
  lease, invalidate independent/ownerfirst; same-task reentry/inherited-child
  measurement refuses BEFORE lease/I/O. Parsed physical time adds RTT even if
  rejected/stale; adapter warmup/calibration no qualityRTT. Honest installed/
  stale/failed/rejected partition, old failure/reject streak, no accepted alias,
  no rollback/roundwide lineage/scheduling invention. Exact original read order,
  extraUTC/signing and distinct market/Hub floors preserved.

  ADDITIVE prerequisite ONLY; existing ClockSync/Hub/adapter/admin entrypoints
  unchanged until separately claimed complete migration. No source authentication,
  currentENTRY/finaltrustedclock/correctedqualityUTC/full69INCLUDING18P/common
  virtualledger/preludes/collector/compiler/engine/recheck/durability/fullR11gate
  or mutations. Countversion debt unchanged. Same checkout/main/Claude memory;
  useruntilactualcap ACTIVE, no new lane/branch/pause/routine approval.

"""
hf = ROOT / "docs/HANDOFF.md"
before = hf.read_bytes()
text = before.decode()
nl = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "ALL6pathsFROZEN; NEXT fixedprovider/bootstrap finiteAPI before actualHub/adapter/adminhookclosure; noENTRYauthority."
new = "ALL6pathsFROZEN; CLAIMnextbootstrap routerONLYNEWdomain/clock_service.py+admin/ctl/clock_service.py; recorderONLYNEWctl/test_clock_service.py AFTERclaimcommitSYNC+finitev2adopt; alloldpathsunchanged/noactualruntimehookclosure/ENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
up = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
ub = up.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-owned-clock-result.json").read_bytes())
assert sha(ub) == prior["updater_sha256"]
with (HERE / "runtime-clock-bootstrap-history/update-memory-before-bootstrap-claim.py").open("xb") as stream:
    stream.write(ub)
ut = ub.decode()
at = ut.index("CURRENT ")
memory = f"CURRENT {now} supersedes olderstatus. SAME R11/claim/Claude memory.\n" + note.split("\n", 1)[1] + "\n"
assert hf.read_bytes() == before and up.read_bytes() == ub
hf.write_bytes(plain.replace("\n", nl).encode())
up.write_bytes((ut[:at] + memory + ut[at:]).encode())
print("Existing R11 claim updated; source/test writes await claim commit, SYNC and finite adoption")
