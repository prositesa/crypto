"""Checkpoint exact accepted focused evidence in existing HANDOFF/shared updater, no new memory."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
evidence_path = HERE / "quality-publication-root-evidence.json"
assert hashlib.sha256(evidence_path.read_bytes()).hexdigest() == "5463fb8e7ed33f002f940563a63ffcea41a01be13d9205325071807ebb23b0c8"
e = json.loads(evidence_path.read_bytes())
assert e["linux"]["tests"] == 274 and e["windows"]["tests"] == 271
assert all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest for name,digest in e["expected"].items())
peer = HERE / "quality-publication-independent-review.json"
peer_hash = hashlib.sha256(peer.read_bytes()).hexdigest()
note = f"""- LATEST {datetime.now(UTC).isoformat()}, SAME win-naji/main/Codex session01a15413.
  SAME R11 ACTIVE. Claim4ac102e6 committed+normalSYNC BEFORE code; adopted
  finite legacy quality API21388cc3/bd2b6d1a, rootb67512d3/all14pins exact.
  Root compatibility supplement70bcfe47 preserves baseAPI and OLD7tests:
  STOREonlycapture (MarketViewImpl remains exact5reads), original stored IS
  PassResult symbol/global identities, native original ContractRecord20fields
  BEFORE strict model_validate/no serialization/default repair. No new UTC
  convention or clock call. Codequality1626e31e/publishereb5575f1/stateadb14e67
  +NEWtest9de54b91 implemented. Root462cbc95 independently proves31publisher+
  40state old qualified function BYTE+AST exact and WHOLEMarketViewImpl AST
  unchanged; only2publisher/9state original functions change.

  Actual producer now retains complete original work universe INCLUDING
  EXCLUDED/LISTING_UNKNOWN, snapshot/record/admission/requirements/SHOWN
  inputs/provisional/final/global and distinct original M0/laterhostU/estimate.
  Exact legacy splitfloor/timecallorder preserved. judgment_utc_ns ALWAYSNone;
  InputVerdict.since and nullable receipts remain original/older, only verdict
  as_of=M0. Full pure aggregate/time/global-clock binding, strict complete
  originals before reconstruction, separate private/legacy/outward graphs.
  One immutable publication pointer/private control predecessor beforeM0;
  all copies+both shells before final identity check/one swap. Reentrant
  disconnect/invalidation/listing ABA/direct/nestedpass cannot resurrect
  provenance: compatible legacy result publishes with provenanceNone. Any
  valid disconnect incl empty/unrelated clears; actual listing changes clear;
  equalrecordrefresh/ordinaryticks never renew original judgment time. Direct
  legacypartial/unknownpublish remains legal and never creates full provenance.

  FIRST/ONLY Windows271PASS2.79s=76new+195old across8unitmodules; command0,
  noerror/fail/skip/deselection. FIRST/ONLY Linux274PASS35.28s=same271+3exact
  architecture. Windows0e8de92a receipt7357fa24/XML751348b1/identityed15c700;
  Linux038ee620 receipt1d9a4f70/importsd2b1f7a8/XML7bff5d1f. Actual3.14.6/
  3.14.8/gate500/-B/freshprivatepaths,11Win/12Linux actualorigins/externalpins.
  ALL917 canonical BEFORE/AFTER/CURRENT EXACT at root23:14:48.984794UTC and
  independent23:15:15.075134UTC BEFORE THIS HANDOFF edit. Root5463fb8e reads
  exact XML/collection sets and raw owned717e423e92d3 exited0/noOOM/inspect+
  exactIDrm0, b04/UID1000/networknone/ROrepo/privatecache. No repeatclock/
  StageA/cash/memory tests. Source/test3statics eachPASS; source strictmypy
  explicitly no-incremental, test strictmypy normalcache (no false flag claim).
  Initialsource3Ruff+2mypy/formatRED and initialtest16style+4typing/formatRED,
  intermediate1regexstyleRED, genuine drafts preserved. No runtimeRED/rerun.

  Pre-runtime source-read corrections: first misplaced disconnect-clear moved
  off ordinary tick; native originaltypes before model repair; five-read facade
  and stored-result identity preserved; Pydantic Listing fixtures replace no
  dataclass; actual stale SETTLING is LISTING_UNKNOWN; actual model_validate
  reentrant hooks and genuine Decimal encoding/oldsince tests. No economic,
  quality, clock, money limit or historical replay change. Peer currentfile
  {peer_hash[:16]} retained for final read; raw review can update separately.

  Allcurrent3source+NEWtest FROZEN. This is actual structural quality provenance,
  not frozenrawfacts/history/proof rollback/thread safety/currentness/source
  authentication/ENTRY. Before-store exception installs no candidate; real
  reentrant control remains applied. Legacy after-store memo failure can follow
  successful publication, no all-pass transaction claim.

  NEXT SAME R11 read/cache actual SAMErepository root/mutex/public captures,
  concrete privately owned clock probe/install/invalidation and ALL actual
  writer hooks. estimate() is pure; async measure_once records before return,
  so a later notification is insufficient. External adapter/ctl estimator
  aliases must not grant owner authority. Actual common private virtual ledger,
  corrected original qualityUTC producer, full69categories INCLUDING18P actual
  operations/compiler, initialUPPER BarClock+StageA, engine/recheck/lifecycle/
  durability/fullR11gate+mutations still unfinished. Stateproducer map6b09c0be/
  07365616 supersedes prior8820/ebd after exact loopmon reference correction;
  oldpair preserved. Countmetadata UNFIXED/versioned debt. Clockplaneab63569
  publication64/64EXACT retained. Latest normal4ac sync routerreachable5drift;
  no fresh router health/deploy. UseruntilactualcapACTIVE; no pause/newlane.

"""
target = ROOT / "docs/HANDOFF.md"
before = target.read_bytes()
text = before.decode("utf-8")
newline = "\r\n" if "\r\n" in text else "\n"
plain = text.replace("\r\n", "\n")
header = "## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n"
assert plain.count(header) == 1
plain = plain.replace(header, header + note, 1)
summary = "  أُضيف فحص الساعة المجهّز مسبقًا والقراءة المباشرة؛94 اختبارًا على Windows و98 على Linux نجحت.\n"
assert plain.count(summary) == 1
plain = plain.replace(summary, summary + "  أُضيف حفظ حزمة تقييم الجودة كاملة بمصادرها الأصلية؛271 اختبارًا على Windows و274 على Linux نجحت.\n", 1)
old = "CLAIMnext actualqualitypublication: routerONLY NEWquality_publication.py+publisher.py+state.py; recorderONLY NEWtest_quality_publication.py AFTERclaimsync+finiteAPIadoption. Oldtests/clockplan/StageA/cash FROZEN. LegacycorrectedUTC UNAVAILABLE; no ENTRYauthority. Actualowner/complete69INCLUDING18P stillunfinished."
new = "Qualitybatch1626/eb557/adb14+newtest9de54 implemented FIRST271WindowsPASS2.79s/ONLY274LinuxPASS35.28s,917unchanged/12pins/root5463 actualproof,31+40oldfuncs exact+wholeMarketViewASTunchanged. Allsource/testsFROZEN; NEXT actualSAMErootowner/capturedsources/clockprobeinstall/complete69INCLUDING18P; legacycorrectedUTC UNAVAILABLE/no ENTRYauthority."
assert plain.count(old) == 1
plain = plain.replace(old, new, 1)
assert target.read_bytes() == before
target.write_bytes(plain.replace("\n", newline).encode("utf-8"))
updater = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
upbefore = updater.read_bytes()
prior = json.loads((HERE / "shared-memory-inplace-quality-publication-claim.json").read_bytes())
assert hashlib.sha256(upbefore).hexdigest() == prior["updater_sha256"]
with (HERE / "quality-publication-history/update-memory-before-quality-result.py").open("xb") as stream:
    stream.write(upbefore)
uptxt = upbefore.decode("utf-8")
needle = "CURRENT 2026-10-19T22:56:"
# Select the existing latest claim CURRENT line by its actual distinguishing text.
at = uptxt.index("CURRENT ")
memory_note = f"""CURRENT {datetime.now(UTC).isoformat()} supersedes olderstatus. SAME R11/claim/Claude memory.
Qualitybatch source1626e31e/eb5575f1/adb14e67+newtest9de54b91 implemented AFTER4ac
claim+sync, API21388cc3/bd2+rootb675/all14pins+compat70bcfe47. STOREonlycapture,
WHOLEoldMarketViewAST exact5reads;31publisher+40state oldfuncbytes/ASTexact/root462c.
ActualfullrowsinclEXCLUDED/LISTING_UNKNOWN/originalsnapshotrecord/admission/
requirements/SHOWNinputs/provisional/final/global andM0/laterU/estimate. UTCjudgment
ALWAYSNone, oldsplitfloor+clockcalls retained; oldsince/nullabletimes unchanged.
Strictcomplete20nativeContractRecordfields BEFOREmodel_validate/repair,noJSON,
Decimalencodingpreserved; separateprivate/legacy/outwardgraphs. Actualstored IS
PassResultidentitykept. PrivatewriterbeforeM0/allcopies+2shells THEN controlcompare/
oneswap; anydisconnectinclEMPTY/unrelated, invalidation/listingABA/direct/nested
pass can'tresurrectprovenance. Reentrantchanged=>legacyresult+provenanceNone;
directpartial/unknownlegacyneverupgrades; equalrefresh/ordinaryticksdon'tretime.
FIRSTONLYWindows271PASS2.79s=76new+195old8modules, wrapper0/noerror/fail/skip/deselect.
FIRSTONLYLinux274PASS35.28s=same271+3exactarch. Root5463fb8e ALL917beforeafterCURRENT
exact23:14:48.984794UTC+peer23:15:15.075134UTC BEFOREHFedit;11Win/12Linuxpins/origins,
actual3.14.6/3.14.8/gate500/-B/privatefreshpaths/b04UID1000networknoneRO. Win0e8de92
receipt7357fa24/XML751348b1/identityed15c700; Linux038ee620 LR1d9a4f70/importsd2b1/
XML7bff5d1f, exactowned717e423e92d3 exit0/noOOM/rawinspect+rm0. Source/test3statics
PASS(source--no-incremental,testnormalcache); firstsource3style/2typing+formatRED,
test16style/4typing+formatRED/intermediate1regexstyleRED andgenuinedraftsretained.
ReadfixesONLY: misplaceddisconnectblock, originalnativechecks, oldfive-view/identity,
ListingPydanticfixture/actualstaleSETTLINGunknown/modelvalidatehooks/Decimalencoding.
No runtimeRED/rerun/norepeatclock/StageA/cash. No limit/economic/replaychange.
All3sources+newtestFROZEN. No rawfact/hysteresis/proofrollback/thread/sourcecurrentness
or ENTRYauthority. Copiedfailedwriterdoesn'tundoactualreentrantcontrol; afterstore
memo failuremayfollowrealpublication. Actual SAMErootlock/publiccaptures/private
clockprobe+install+ALLwriterhooksNEXT; estimatepure, asyncmeasure recordsbeforereturn;
externaladapter/ctlaliasesnotauthority. Commonvirtualledger/correctedqualityUTC/
full69INCLUDES18P/initialUPPERBarClockStageA/engine/recheck/lifecycle/durability/full
R11gate+mutationsunfinished. Stateproducermap6b09/0736 correctsloopmonref(old8820/
ebdpreserved); countversiondebtunchanged. Clockplaneab64pubexactretained. Last4ac
normalsync routerreachable5drift,no newhealth/deploy. UntilactualcapACTIVE,sameclaim.

"""
assert updater.read_bytes() == upbefore
updater.write_bytes((uptxt[:at] + memory_note + uptxt[at:]).encode("utf-8"))
print("Existing HANDOFF checkpoint and SAME memory updater changed; no new memory; runtime proofs predate doc edit")
