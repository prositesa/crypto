"""Current exact claim in the SAME existing note updater, preserving prior bytes."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
target = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before = target.read_bytes()
expected = json.loads((HERE / "shared-memory-inplace-clock-bracket.json").read_bytes())["updater_sha256"]
assert hashlib.sha256(before).hexdigest() == expected
history = HERE / "stage-a-originals-history/update-memory-before-9223d1ac.py"
with history.open("xb") as stream:
    stream.write(before)
needle = "CURRENT21:59UTC supersedes older status below."
note = """CURRENT22:10UTC supersedes olderstatus. SAME claim/checkout/Claude memory.
EXACT CLAIM9223d1ac committed+SYNC COMPLETE beforeanynewsource: router_tests ONLY
NEWsrc/trader/risk/stage_a.py; recorder_review ONLYNEWtests/unit/risk/test_stage_a.py;
venuesread/cachepeer; rootintegration/HF/SAME2memory/Git/sync/checkhelpers. FINAL
StageAAPI95bbdd66/peerccf7ca23/rootadopt48b17e1f fullyread,10sourcepinsEXACT. Required
actualoriginalbars/completeness/decisionmapping/TF/BarClock/method +3externalanchors;
strictoriginalcompletefields/nativeEWMAtypes beforedefaults; detachallgraphs;
realpublicderiveONCE +FULLtypedstoredDerived/policymethod comparison,numericDecimal.
BinddecisionTF/contextnow andeachmappedbar.symbol/TFinclunused; preserve missing/
empty/unusedrows/order/negativequality. No fabricatedDerived/lowermethodlimits.
DirectDTOuntrusted. Firstcapture arithmeticONLY, no actualsource/bracket/clockauth.
FutureownerMUSTconsumeconservativeupperuncertaintyceilFROMSTART, no retrorewrite.
SAMEsourcecontract updatedINPLACEdesignv4JSON7c00b436/MDdf0bd9f0, rootadoption
source-owner-clock-root-adoption.json;393amendment/4312designreviewread. Exactv3
9625/b378archived. Finaltrustedmono/UTC/mono,currentU+offset,fulljointtemporal+
18conditionalops, smallactualpostreadimmutableevidencebeforeONEswap/SAMElock;
actualowner/hooks/completecompiler/entryclockrule/engine/recheck/lifecycle/
durability/fullR11gate+mutations remainUNIMPLEMENTED, no partialprofilepermission.
Clock036 checkpoint54/54EXACT main036/sync-state75fe3e53 (includesactualSAME2notes).
Finalpeer1643151d/09eff602 readsupdatedb4f64sourcefreeze; prior234/71c pairpreserved.
Clockd08f/test4f3c FIRST183Win0.70s/ONLY319Linux33.48s acceptedbounded; alloldclock+
9cashsource/testpathsFROZEN. No repeatedcompletedchecks. CountmetadataUNFIXED/
versionedcompatdebt preserved. NewStageAownstatics allowed, no runtimeuntilfreeze+
root/peerreview. Exactnextstep inspectnewsource/testauthorpins, actualgenuine
fixture thenfocusedWindows/Linuxchecks withimmutablepaths, same taskuntilcap.

"""
text = before.decode("utf-8")
assert text.count(needle) == 1
assert target.read_bytes() == before
target.write_bytes(text.replace(needle, note + needle, 1).encode("utf-8"))
print("Updated existing shared-memory updater claim; previous bytes retained")
