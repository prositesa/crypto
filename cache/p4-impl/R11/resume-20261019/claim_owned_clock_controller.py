"""Claim next internal producer prerequisite in SAME R11 before implementation."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
pub = json.loads((HERE / "source-prerequisite-bb2ff87e-publication.json").read_bytes())
assert pub["allExact"] and len(pub["objects"]) == 64
assert pub["referenceHeads"]["main"] == "bb2ff87e1dd9aa31d544d6e99cf281077d47b792"
api_bytes = (HERE / "owned-clock-controller-api.json").read_bytes()
assert hashlib.sha256(api_bytes).hexdigest() == "daacf6c64700208ad0019624b58750bf199bbec9767486c09a65f0834f4ea6db"
assert hashlib.sha256((HERE / "owned-clock-controller-api.md").read_bytes()).hexdigest() == "0ed320d5273033d7919863191e59cd487afdd2e983ba77220163fe7bbedf0cb6"
api = json.loads(api_bytes)
for name, pin in api["source_pins"].items():
    raw = (ROOT / name).read_bytes()
    assert (hashlib.sha256(raw).hexdigest(), len(raw)) == (pin["sha256"], pin["bytes"]), name
for name in ("src/trader/risk/clock_source.py", "tests/unit/risk/test_owned_clock_source.py"):
    assert not (ROOT / name).exists(), name
now = datetime.now(UTC).isoformat()
note = f"""- CLAIM {now}, SAME win-naji/main/Codex session01a15413.
  SAME R11 ACTIVE. Prerequisitecheckpointbb2ff87e committed+normalSYNC;
  selective64/64 EXACT mainbb2ff87e/sync-statee091a54b includes SAME2Claude
  notes, sources/tests, actualFIRST98Windows/ONLY102Linux/rawroot5ddb248c,
  finalpeered0fc28e/eb8a060a and preservedfirst/staticRED/reviewhistory.
  Canonical919 observations remain timestamped BEFORE resultHF changes.
  Allprior focused checks retained; no routerdeployment/newhealth.

  NEXT EXACT OWNERSHIP AFTER THIS CLAIM COMMIT+SYNC AND finiteAPIroot/peer
  adoption: router_tests ONLY src/trader/risk/memory_store.py and NEW
  src/trader/risk/clock_source.py. recorder_review ONLY NEW
  tests/unit/risk/test_owned_clock_source.py PLUS explicit constructor/config
  helper migrations in tests/unit/risk/test_memory_store.py,
  test_cash_memory.py and test_memory_publication_capture.py. Exactly8current
  constructor sites, including unsupported-durable negative (supply config so
  missing-argTypeError cannot mask real validation). Economic inputs/expected
  financial results unchanged. Allothercode/tests incl69current clockfuncs,
  clockplan/quality/StageA/cash kernels/replay FROZEN. venues independentread;
  rootHF/SAME memory/Git/sync/checks. NOsource/testedits untilsync+APIadoption.

  FiniteAPI daacf6c6/0ed320d5 rootFULLREAD/all23pins verified. REQUIRED explicit
  OwnedClockConfig(source,policy,clock,time_source), no externalestimator/
  rawsample/history import or optionalowner/profile. Constructor performs no
  clock/network read; privateprober and empty nonrestored snapshot per repo.
  Private _OwnedClock child on SAMEfinancial/auditRoot and SAMEpublicationLock;
  controller capture/estimate/probe/invalidate only, no setter/rawimport.
  Probe captures actual WHOLEroot, awaits actualfixedsource offlock, prebuilds
  allstrictgraphs+installed/stale returns and candidate offlock; ANY rootchange
  =>ClockInstallStale/no auto-rebase/retry. Only invalidation builds ONE native
  fixedfieldRoot shell from LATESTfinancial references under SAMElock, never
  stale-drops known control; repeated equal invalidation changesidentity.
  Existing financialprepare carriesbase.clock; finalCAS then sees sourcechange
  despiteunchangedpublicstamp. Originalduplicate/minimalreductions preserved.

  Strict ORIGINAL fullpolicydeclared7fields/native types BEFORE any model_dump/
  snapshot/model_validate/defaultrepair; existing ClockOffsetSnapshot alone
  can repair a deleted default and is insufficient here. Storeddefaultvalues
  legitimate/no fields_set requirement. Privateprober/policy/samples/views/
  returngraphs detached; no time/source/model/codec/copy/returnconstruction
  under candidateLock. Invalidation onlyconstantnativeRootshell allocation;
  failurebefore swap surfaces, no false success or rollback competingcontrols.

  RootdirectionA internal prerequisite ONLY, no actualClockSync/Hub/adapter/
  ctlwriter closure, sourceauthentication/finaltrustednativeclock/ENTRY/full
  sourceprofile. Futureactualwritercutset includes bothadminwirings/marketclient
  +signerreadfacade; rounds needhonestinstalled/stale partition, not invented
  RoundReport.accepted; futurecontentionbackoff unadopted. Commonvirtualledger,
  correctedoriginalqualityUTC/complete69INCLUDING18P/preludes/collector/compiler/
  engine/recheck/lifecycle/durability/fullgate+mutations stillunfinished; count
  compatibilitydebt unchanged. Same task/checkout/main/Claude memory, useruntil
  actualcap ACTIVE; no pause/newlane/provider memory or newroutineapproval.

"""
path = ROOT / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode()
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "ALL4pathsFROZEN; NEXT internalownedclockroot/controller finiteAPI+8explicitfixturemigrations; actualallproducerhooks/fullsourceadmissionstillmissing/noENTRYauthority."
new = "CLAIMnextinternalownedclock: routerONLYmemory_store.py+NEWclock_source.py; recorderONLYNEWtest_owned_clock_source.py+exact8configconstructormigrations inoldmemory/cashmemory/capturetests AFTERclaimcommitSYNC+finiteAPIadopt. ALLotherpathsFROZEN; noactualruntimehook/ENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
assert path.read_bytes() == before
path.write_bytes(plain.replace("\n", newline).encode())
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
upbefore = updater.read_bytes()
previous = json.loads((HERE / "shared-memory-inplace-source-prerequisite-result.json").read_bytes())
assert hashlib.sha256(upbefore).hexdigest() == previous["updater_sha256"]
history = HERE / "owned-clock-controller-history"
history.mkdir(exist_ok=True)
with (history / "update-memory-before-owned-clock-claim.py").open("xb") as stream:
    stream.write(upbefore)
uptxt = upbefore.decode()
at = uptxt.index("CURRENT ")
memory_note = f"""CURRENT {now} supersedes olderstatus. SAME R11/claim/Claude memory.
bb2ff87e noninstallprobes+lockedcaptures committed+normalSYNC/selective64EXACT
mainbb2ff87e/synce091a54b inclSAME2memory/finalpeered0fc28e+eb8a/root5ddb/raw
FIRST98Windows(exact1knownProactorDESELECTED)/ONLY102Linux(incldebt+3arch).
919exactobservations timestampedBEFOREresultHFedit. No priorfocusedrerun.
NEWCLAIM internalownedclock PREREQUISITEONLY AFTERclaimcommitSYNC+APIrootpeeradopt:
routerONLYmemory_store.py+NEWclock_source.py; recorderONLYNEWtest_owned_clock_source
plus8exactctor/confighelpermigrations inoldmemory/cashmemory/capturetest(including
negativeunsupported-durableconfigpresent); venuespeer/rootHF/SAME memory/checks.
API daacf6c6/0ed320d5 rootFULL/all23pins, source/testeditsWAITsync+adoption.
RequiredexplicitOwnedClockConfig/sourcepolicyClock/Asyncsource, privateprober/no
externalestimator/sample/historyimport/nooptionalowner/profile. Emptyprivateclock
SAMEfinancial/auditRoot/SAMElock. Capture/estimateofflock; actualfixedprobeawait+
allgraphs/returns/candidateofflock; STRICTWHOLErootCAS anypublication=>Stale,
noautorebase/retry. OnlyinvalidateONEconstantnativeRootshellfromLATESTfinancial
refsunderSAMElock/nondroppable/repeatfreshidentity; existingpreparecarriesclock.
Originalduplicate/minimalreduceunchanged. OriginalFULLpolicy7nativefieldsBEFORE
anydump/snapshot/validate/defaultrepair, nofields_set/storeddefaultsvalid.
Allothercode/tests/69currentclockfuncs/replay/economicsFROZEN. No actualHub/ClockSync/
adapter/adminhookclosure/finalnativeclock/ENTRY/authentication; futurehonestinstalled
vsstale rounds/backoffNOTadopted. Commonvirtualledger/correctedqualityUTC/full69
INCLUDES18P/preludes/collector/compiler/engine/recheck/lifecycle/durability/fullR11
gate+mutations+countversiondebtunfinished. Routerlatestnormalsync reachable5drift,
no freshhealth/deploy. UntilactualcapACTIVE/sameunfinishedtask/no newlane/memory.

"""
assert updater.read_bytes() == upbefore
updater.write_bytes((uptxt[:at] + memory_note + uptxt[at:]).encode())
print("SAME owned-clock prerequisite claim recorded; all product edits WAIT claim sync+adoption")
