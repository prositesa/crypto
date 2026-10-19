"""Claim SAME R11 two concrete prerequisites before any product edit; retain existing memory."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
pub = json.loads((HERE / "quality-publication-0338364c-publication.json").read_bytes())
assert pub["allExact"] and len(pub["objects"]) == 64
assert pub["referenceHeads"]["main"] == "0338364c2bea07e963ba3f2d2a51f5873cbe4a23"
api_path = HERE / "source-prerequisite-api.json"
assert hashlib.sha256(api_path.read_bytes()).hexdigest() == "a97e0dd4dc1679881d02e1b136fce480451330b3f29e7cf13efc4b4c07dd969a"
api = json.loads(api_path.read_bytes())
for name,pin in api["source_pins"].items():
    raw = (ROOT / name).read_bytes()
    assert len(raw) == pin["bytes"] and hashlib.sha256(raw).hexdigest() == pin["sha256"], name
for name in ("tests/unit/clock/test_probe_candidates.py", "tests/unit/risk/test_memory_publication_capture.py"):
    assert not (ROOT / name).exists(), name
target = ROOT / "docs/HANDOFF.md"
before = target.read_bytes()
text = before.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
note = f"""- CLAIM {datetime.now(UTC).isoformat()}, SAME win-naji/main/Codex session01a15413.
  SAME R11 ACTIVE. Qualitycheckpoint0338364c committed+normalSYNC COMPLETE.
  Selective64/64EXACT main0338364c/sync-state62d0f523 includes actual SAME2Claude
  notes, all12code/test paths, finalpeera746a2ae/ef61c1eb, actualFIRST271Windows/
  ONLY274Linux and root5463fb8e. New/sourceold71functionbyteproof462cbc95,
  all917before/after/current readbacks timestamped BEFORE rootHF edits retained.
  Router latest normal033sync reachable5drift; no newhealth/deployment. No repeat
  completed quality/clock/StageA/cash checks absent actual relevant code change.

  EXACT NEXT OWNERSHIP AFTER THIS CLAIM COMMIT+SYNC AND finite API ROOT/PEER
  adoption: router_tests ONLY src/trader_domain/clock.py (ADD noninstall
  ClockOffsetEstimator.probe_once/probe_once_async; all67current functions
  BYTE+AST unchanged), src/trader/risk/memory_store.py (ADD private
  _capture_root under SAME existing _publication, four initial/public pointer
  callsites only; all heavy work outside; finalCAS unchanged). recorder_review
  ONLY NEW tests/unit/clock/test_probe_candidates.py and NEW
  tests/unit/risk/test_memory_publication_capture.py. venues independentread;
  rootintegration/HANDOFF/SAME existing memory/Git/sync/focusedchecks. No edits
  until claim sync+finiteadoption; ALL other sources/tests FROZEN.

  FiniteAPIa97e0dd4/0fe8d197 rootFULLREAD,13source/design pins exact. Actual
  probe uses unchanged _probe_start/source/_probe_finish and NEVER record/
  invalidate/estimate or rollback. Preserve actual native read/source/error/
  cancellation order. Probe method itself cannot prevent unrelated external
  estimator writers; no alias isolation/source authenticity claim. Repository
  read/lookup/load_context/initialcommit captures one actual root under same
  writer lock; all validation, dict traversal/fullbytes/modelcopies/prepare
  remain outside. Existing exact duplicates, minimal reductions, finalCAS/
  one publication/TTL/cash/economic outcomes unchanged. No new DTO/require_sources
  flag/alternatecommit/newclockroot/clockowner/sourceproof/ENTRY permission.

  RootdirectionA is PREREQUISITEONLY, no actual application admission wired.
  Later actual SAMEcommit must require full private governed source association
  before real ENTRY, with original committedretry/reductions preserved. Actual
  privately constructed clock prober/root snapshot and ALL ClockSync/Hub/adapter/
  ctl invalidation hooks remain separate unfinished work; estimate is pure,
  measure_once_async installs before return. External aliases cannot confer
  authority. Common virtual ledger, original corrected qualityUTC, complete
  collector/statepreludes/full69+18P/compiler/initialUPPERBarClock+StageA,
  engine/recheck/lifecycle/durability/fullR11gate+mutations still incomplete.
  Countversiondebt unchanged. UseruntilactualcapACTIVE; same task/checkout/memory.

"""
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "Allsource/testsFROZEN; NEXT actualSAMErootowner/capturedsources/clockprobeinstall/complete69INCLUDING18P; legacycorrectedUTC UNAVAILABLE/no ENTRYauthority."
new = "CLAIMnext prerequisiteONLY: routerclock.py ADD2noninstallprobes/all67oldfuncsexact+memory_store.py SAMElock4rootcaptures; recorderONLYNEW test_probe_candidates.py+test_memory_publication_capture.py AFTERclaimSYNC+finiteAPIadoption. AllotherpathsFROZEN; no actualowner/ENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
assert target.read_bytes() == before
target.write_bytes(plain.replace("\n", newline).encode("utf-8"))
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
upbefore = updater.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-quality-publication-result.json").read_bytes())
assert hashlib.sha256(upbefore).hexdigest() == prior["updater_sha256"]
history = HERE / "source-prerequisite-history"
history.mkdir(exist_ok=True)
with (history / "update-memory-before-source-prerequisite-claim.py").open("xb") as stream:
    stream.write(upbefore)
uptxt = upbefore.decode("utf-8")
at = uptxt.index("CURRENT ")
memory_note = f"""CURRENT {datetime.now(UTC).isoformat()} supersedes olderstatus. SAME R11/claim/Claude memory.
Quality0338364c committed+SYNC; selective64/64EXACT main0338364c/sync62d0f523 incl
SAME2memory/finalpeera746+ef61/root5463 actualFIRST271Windows/ONLY274Linux,917
timestampedcurrentbeforeHFedit. Allquality4pathsFROZEN; no routine completedreruns.
NEWCLAIM2concreteprerequisites AFTERclaimcommit+sync+APIrootpeeradopt: routerONLY
clock.py ADDprobe_once/probe_once_async(noinstall) all67oldfuncsBYTE+ASTexact,
memory_store.py ADD_capture_root SAMEexisting_publication for4public/initial
rootcaptures; heavyvalidation/find/modelcopy/prepareOUTSIDE/finalCASunchanged.
RecorderONLYNEWtest_probe_candidates.py+NEWtest_memory_publication_capture.py;
venuespeer; rootHF/SAME memory/Git/sync/checks. APIa97e0dd4/0fe8 rootFULLREAD,
13pinsexact. SourceeditsWAITclaimsync+adoption. Allotherpaths/oldtestsFROZEN.
No clockroot/owner/appENTRY/newflags/alternatecommit; existingrepo captured-budget
componentONLY. Probe errors/cancel propagate/noinstall; externalwritersstillcan
mutatelegacyestimator. Actual sameRootclockinstall/allHub+adapter+ctlhooks/common
virtualledger/correctedqualityUTC/full69INCLUDES18P/compiler/engine/recheck/lifecycle/
durability/fullR11gate+mutationsremainunfinished; countversiondebtunchanged.
Latest033normalsync routerreachable5drift/no newhealth/deploy. UntilactualcapACTIVE.

"""
assert updater.read_bytes() == upbefore
updater.write_bytes((uptxt[:at] + memory_note + uptxt[at:]).encode("utf-8"))
print("Existing SAME R11 claim/HANDOFF/memory updater changed; product still WAIT sync+API")
