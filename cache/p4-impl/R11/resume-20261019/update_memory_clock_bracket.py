"""Prepend this checkpoint to the existing shared-note updater; no new memory."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
target = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before = target.read_bytes()
assert hashlib.sha256(before).hexdigest() == "f78e4eaef2d2d0999adebad1d2119b102d7f1f25bd1eca75c7789acb87f8a7f2"
history = HERE / "clock-bracket-history/update-memory-before-036dffac.py"
with history.open("xb") as stream:
    stream.write(before)
assert history.read_bytes() == before
needle = "CURRENT21:40UTC supersedes older status below."
note = """CURRENT21:59UTC supersedes older status below. SAME claim/canonicalcheckout/memory.
Checkpoint036dffac adds pure ClockOffsetSnapshot.project_bracket, sourced08f4f54,
newtest4f3ce968. Existing57qualifiedfunctionbytes andENTIREoldmoduleAST unchanged
afterremovingexact8newdefs+one method. Old U+offset/thresholds/point/signing/readorder
intact. New exactcompletepolicy/types BEFOREdefaultrebuild; detachedsnapshot/before/
after graphs. Exact p0/<Q/=Q/>Q signedintervals, stableoriginalslotrank+ALLbetter
intervaldisjointness acrossclosedbracket; separate membership/state+orderedreasons/
inclusiveuncertaintybounds. No hostreads/sourceauth/ENTRYauthority.
FIRST actual Windows183PASS0.70s=164new+19snapshot, command0/noinfra/deselection/
fail/error/skip. Actual3.14.6/gate500/-B/UUIDprivatefreshpaths/3actualorigins and
beforeafterCURRENTpins EXACT. clock-bracket-windows-071a6d252bd24ee48b63d7d89da990d3
receiptcb63b1f2/XMLa9cb8ebc. ONLYactualLinux319PASS33.48s=164new+19snapshot+
100estimator+32alarm+4arch, includesbotholdasynccontrols. All911canonicalbefore/
after/CURRENTexact,6externalpins/actualorigins; pinnedb04/3.14.8/UID1000/networknone/
ROrepo/privatecache/gate500, exactowned1795d78a exited0/noOOM/cleanup0/rawinspect.
clock-bracket-linux-c207b8726fbf47f6a30fbac4a19baadd receiptf52131f4/imports66d7b604/
XMLb57daa6c; rootactualread6070dc6a provesexactXML/collection/Windows subset/allpins.
Independentfullsource/tests/statics/helpers/rawreviewCLOSED JSON23412814/MD71c92c4e.
HFupdatedAFTERall911currentreadbacks. Source/newtestRuff/format/strictmypyPASS;
initialsourceformat/linelength andtestcomplexity/branchcount errorskept andfixed
BEFOREruntime. No repeats, runtimeRED/fullR11gate/mutations/performance/deployclaim.
Cashf7f03ab4 selectiveproof57/57 EXACT atmainf7/sync-state95659baf includesSAME2
actualClaude notes+final81/77proofsandreviews. No wholecachemirrorclaim/exclusions
unchanged. Cash/sourcefiles FROZEN; allacceptedcash/clock focusedchecks retained.
NEXT EXACT sameR11: rootreview finite StageA-originals producerproposal oncewritten,
bindactualorderedbars/completeness/decisionbars/timeframe/actualBarClock/method to
FULLstoredDerived including fieldsomittedbyderived_hash; claim exactsourcepaths,
commit+sync BEFOREimplementation. Actualowner/sourcehooks/completejointtemporal
certificate/18conditionalpreludes/engine/recheck/lifecycle/durability/fullR11 unfinished.
Cache-only source-owner-clock-amendment393af978 rootfullyread, independentdesign
reviewpending; oldv3originals preserved unchanged. Trustedfinalmono/UTC/mono,current
U+offset, preparedscalarchecks+actualimmutableobservationassociation underSAMElock
beforeONEswap, NO projector/estimator/codec/arbitrarycallback inside. No partial
StageBprofile accepted or actual clockusable/sourceauth inferred. Countmetadata
UNFIXED/versionedgolden/replay/priorcompatdebt remains; no historicalbyte rewrite.
User continuousuntilusagecap ACTIVE; no new lane/checkout/provider memory/approval.

"""
text = before.decode("utf-8")
assert text.count(needle) == 1
text = text.replace(needle, note + needle, 1)
assert target.read_bytes() == before
target.write_bytes(text.encode("utf-8"))
print("Updated existing shared-memory updater only; previous bytes preserved")
