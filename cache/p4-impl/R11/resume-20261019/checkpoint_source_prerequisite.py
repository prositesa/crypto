"""Record actual focused results in existing HANDOFF and SAME memory updater only."""
import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--peer-hash", required=True)
parser.add_argument("--peer-current-utc", required=True)
args = parser.parse_args()
e_path = HERE / "source-prerequisite-root-evidence.json"
assert hashlib.sha256(e_path.read_bytes()).hexdigest() == "5ddb248cd3964d0950f7032e6d031ce69c90c2438eec4bd9c66e1ddedd7d5448"
e = json.loads(e_path.read_bytes())
assert e["linux"]["tests"] == 102 and e["windows"]["tests"] == 98
peer = HERE / "source-prerequisite-independent-review.json"
assert hashlib.sha256(peer.read_bytes()).hexdigest() == args.peer_hash
linux = json.loads((HERE / e["linux"]["folder"] / "receipt.json").read_bytes())
assert all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest for name, digest in linux["hashes_after"].items())
assert len(linux["hashes_after"]) == 919
now = datetime.now(UTC).isoformat()
note = f"""- LATEST {now}, SAME win-naji/main/Codex session01a15413.
  SAME R11 ACTIVE. Claim58c3e609+normalSYNC preceded source, rootadoption54d7f38e
  of finiteAPIa97e0dd4/0fe8d197 after full root+peer read/13pins. Implemented
  clock4991e63c: ADD probe_once/probe_once_async using EXACT old start/source/
  finish, no record/invalidate/estimate/rollback. memorye08e883a: ADD private
  _capture_root using SAME actual _publication Lock/pointer, only read/lookup/
  load_context/initialcommit captures replaced. Validation/graph traversal/
  copying/preparation remain outside. All67preexisting clock funcs BYTE+AST,
  WHOLEoldclock AST afteronly2adds stripped, wholememory AST afteronly4calls
  reversed+capture stripped, allother funcs/finalCAS ENTIREtail BYTEexact:
  rootd9ae8801, sourcefreezeb00ff304. No DTO/config/TTL/economic/result change.

  NEWprobe test e189c2e2 and capturetestfe694336 use independent integer
  oracle/native read order, real suspended coroutine/error/cancel/external
  invalidation andrecord without rollback. Real SAME Lock/Event-gated four
  initial captures and genuine before-acquire competing commit/historical
  copied root; real off-lock heavy hooks/nested reads; real Stale/duplicate/
  cross-book safety race with winner actualroot and ALLbook snapshots unchanged.
  Genuine originalduplicate/minimal safety reductions, no fake cash/approval.

  FIRST/ONLY Windows98PASS41.45s=26probe+18capture+54oldmemory, wrapper0,
  exact ONE old Proactor startup debt DESELECTED by fullnode and actually
  recorded; no Windows PASS credit for it. FIRST/ONLY Linux102PASS69.05s=
  same98+that exact oldcase+3architecture, all55oldmemory covered/no deselect.
  No fail/error/skip; raw Winb610eea2 receipt e5befd8b/XML4e15929f/identity1cd53dd0;
  Linux9da22d2f receipt4109179b/importse45f074a/XML6cb03e00. Actual3.14.6/3.14.8,
  gate500/-I/-B/privatefreshcache; actual5Win/6Linux origins/pins. Root5ddb248c
  checks actual uniqueXML/collection/deselectedsets and raw ownedc92e71137494
  exited0/noOOM/exactIDrm0,b04UID1000networknoneROrepo. Canonical919 frozen
  BEFORE firstWindows==LinuxBEFORE==AFTER==CURRENT at {e['utc']}; independent
  current read {args.peer_current_utc}, BOTH BEFORE THIS HANDOFF edit. Peer
  {args.peer_hash[:16]} raw/source/test/helper readclosed; earlier design and
  preruntime review bytes preserved. Source3statics FIRSTPASS/no repairs
  (strictmypy--no-incremental). Test initialRuff6/format1/mypy1 RED preserved,
  final3staticsPASS (testmypy normalcache); native type/style fixes and
  prereuntime stronger MC04+3asyncfinishcases explicit. No runtimeRED/rerun.

  ALLcurrent2source+2newtests FROZEN. Existing captured-budget repository stays
  a component: no private authoritative sourceclock/root/install/realwriter
  hooks, currentness/ENTRY/durability/fullR11 acceptance. External estimator
  writers still exist; probe itself never undoes them. No scheduler/network
  proof from manually driven coroutine. No clockplan/quality/StageA/cash rerun.
  NEXT SAME R11 concrete internalownedclock root/controller prerequisites:
  required explicit source/policy/clock (no externalestimator alias or rawsample
  capability), actualnoninstall probe/rootCAS, invalidation never dropped by
  unrelatedbook, exact8constructor fixture migrations incl negativefixture.
  Actual allHub/adapter/ctl producerhooks and full app association remain later.
  Root FULLread compilerproposalcca8/2aa5; disposition863da7fc preserves actual
  SINGLEupper consumed Z=T//MS-ceil(u_after/MS) FROMSTART/both actualbounds,
  no silent counterfactual loweruncertainty guard. Proposal is NOT complete
  compiler adoption; all69=38T+4A+18P+9K, missing actual producers/closedprelude
  pipeline/originalqualityUTC/commonvirtualledger/fullcollector/compiler/
  engine/recheck/lifecycle/durability/fullgate+mutations remain. Countversion
  debt unchanged. Router lastnormal58c sync reachable5drift; no newhealth/deploy.
  Useruntilactualcap ACTIVE; same task/checkout/branch/sharedClaude memory.

"""
target = ROOT / "docs/HANDOFF.md"
before = target.read_bytes()
text = before.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
old = "CLAIMnext prerequisiteONLY: routerclock.py ADD2noninstallprobes/all67oldfuncsexact+memory_store.py SAMElock4rootcaptures; recorderONLYNEW test_probe_candidates.py+test_memory_publication_capture.py AFTERclaimSYNC+finiteAPIadoption. AllotherpathsFROZEN; no actualowner/ENTRYauthority."
new = "Prerequisiteclock4991/memorye08e+NEWtestse189/fe694 implemented FIRST98WindowsPASS41.45s(exact1knownProactordebtDESELECTED)/ONLY102LinuxPASS69.05s(incldebt+3arch),919preWindowsfreeze/beforeafter/currentexact6pins/root5ddb,ALL67oldclockBYTE/AST+wholemoduleAST/finalCAStailBYTEexact. ALL4pathsFROZEN; NEXT internalownedclockroot/controller finiteAPI+8explicitfixturemigrations; actualallproducerhooks/fullsourceadmissionstillmissing/noENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
summary = "  أُضيف حفظ حزمة تقييم الجودة كاملة بمصادرها الأصلية؛271 اختبارًا على Windows و274 على Linux نجحت.\n"
assert plain.count(summary) == 1
plain = plain.replace(summary, summary + "  حُسّنت سلامة قياس الساعة وقراءة المخاطر؛98 اختبارًا على Windows و102 على Linux نجحت، مع توثيق استبعاد ويندوز المعروف وتغطيته على Linux.\n", 1)
assert target.read_bytes() == before
target.write_bytes(plain.replace("\n", newline).encode("utf-8"))
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
upbefore = updater.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-source-prerequisite-claim.json").read_bytes())
assert hashlib.sha256(upbefore).hexdigest() == prior["updater_sha256"]
with (HERE / "source-prerequisite-history/update-memory-before-prerequisite-result.py").open("xb") as stream:
    stream.write(upbefore)
uptxt = upbefore.decode()
at = uptxt.index("CURRENT ")
memory_note = f"""CURRENT {now} supersedes olderstatus. SAME R11/claim/Claude memory.
Sourceprerequisites after58cclaim+SYNC/APIa97e/0fe8/root54d7(all13pins):
clock4991e63c ADD2noninstallprobes only, SAME native start/source/finish/no
record/invalidate/estimate/rollback; memorye08e883a ADD_capture_root SAMEexisting
publicationLock/readlookupcontextinitialcommit4captures. All67oldclockfuncBYTE+
AST/WHOLEoldASTexact, memory4callsreverse+capturestripwholeASTexact/otherfuncs+
finalCASENTIREtailBYTEexact(rootd9ae/sourceb00f). No config/DTO/economicTTLchange.
Newtestse189c2e2/fe694336: actualintegeroracle/readorder+legacyparity, actualawait
suspend/cancel/nativeerror/externalmutation; SAMErealLock/Eventgates/offlockreal
hooks+nestedreads/historicalroot, genuineCASstaleduplicate/crossbooksafety +full
winnerroot/allbooks unchanged. Exactoriginalduplicate/minimalreductions real.
FIRSTONLYWin98PASS41.45s=26+18new+54oldmemory, wrapper0/noerrorfailskip/exact1
existingProactorDESELECTEDactualnode/notPASS. FIRSTONLYLinux102PASS69.05s=
same98+exactolddebtcase+3arch; all55oldmemory/no deselect. Winb610eea2/e5befd8b/
XML4e15929f/identity1cd53dd0; Linux9da22d2f/4109179b/importse45f074a/XML6cb03e00.
Root5ddb248c all919 preWinfreeze=LinuxbeforeafterCURRENT at {e['utc']}+
peer{args.peer_current_utc} BEFOREHFedit, actual6Linux/5Winorigins/gate500/-I-B/
freshprivatecache/3.14.6/3.14.8. Ownedc92e71137494 exit0/noOOM/exactrm0,b04UID1000
networknoneROrepo/rawinspect. Peer{args.peer_hash[:16]}fullrawreadclosed.
Source3staticsFIRSTPASS/no repair/strictmypy--no-incremental. TestinitialRuff6+
format1+mypy1RED andgenuinefirstdrafts retained, final3PASSnormalmypycache;
styletypes+preruntimeMC04/3asyncfinishproofstrengtheningexplicit. No runtimeRED/
rerun; priorclockplan/quality/StageA/cash NOTrepeated. ALLcurrent4pathsFROZEN.
No sourceowner/ENTRY/currentness/durable/fullR11acceptance, repo capturedbudget
ONLY/externallegacyestimatorwriters still possible. NEXT internalownedclockRoot/
controller explicitconfig/no alias/rawsample, actualprobeCAS/nondroppedinvalidate,
8fixtureconstructorsinclnegativeexplicit. ALLactualHub/adapter/ctlhooks/appjoin
later. Compilercca8/2aa5ROOTFULLread/disposition863da7: SINGLEupperBarClock
Z=T//MS-ceil(u_after/MS)fromstart/bothactualbounds, no counterfactual lower-u
restriction; NOTcompletecompileradoption. All69INCLUDES18P, realproducer/prelude/
originalqualityUTC/commonvirtualledger/collector/compiler/engine/recheck/lifecycle/
durability/fullR11gate+mutations andcountversiondebtunfinished. Routerlast58c
normalsync reachable5drift/no freshhealth/deploy. UntilactualcapACTIVE/sameclaim.

"""
assert updater.read_bytes() == upbefore
updater.write_bytes((uptxt[:at] + memory_note + uptxt[at:]).encode())
print("Existing HANDOFF/SAME memory updater checkpointed AFTER actual919readbacks; no new memory")
