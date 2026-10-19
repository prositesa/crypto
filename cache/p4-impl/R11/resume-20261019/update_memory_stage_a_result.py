"""Update the SAME memory updater with actual Stage A proof; retain its old bytes."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
target = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before = target.read_bytes()
expected = json.loads((HERE / "shared-memory-inplace-stage-a-claim.json").read_bytes())["updater_sha256"]
assert hashlib.sha256(before).hexdigest() == expected
with (HERE / "stage-a-originals-history/update-memory-before-stage-a-result.py").open("xb") as stream:
    stream.write(before)
needle = "CURRENT22:10UTC supersedes olderstatus."
note = """CURRENT22:23UTC supersedes olderstatus. SAME R11/claim/checkout/Claude memory.
StageA originals source74292709/testfc75d2c9 implemented AFTER9223claim+sync.
Strict complete ORIGINAL types before defaults/nativeEWMA preserved; deepdetachall
series/Candles/coverage/keys/clock/method/fullmapping, preserve missing/empty/unused/
order/None/negativequality. Actual3externalV2anchors, eachmappedbar symbol/TF and
sameevaluation TF/contextUTCfloor; actualpublicderiveONCE +FULLtyped storedDerived
and policy method comparison incl hash-omitted metadata. NumericDecimal equality.
Genuine currentdefaultmethod2160H1/400D1 publicderive->evaluate->verify->V2 positive;
actualstress/clusters pairedwithBookTerms, no method/economiclimits relaxed.
FIRSTWindows57PASS12.91s/command0/noinfra/deselect/fail/error/skip; FIRSTONLYLinux
60PASS32.99s=same57+exact3arch. Win328ab43d receiptf72f6066/XML10fafd89; Linux886d521a
receipt2ab4cff2/importsa4431957/XML65f16dc4. Win3.14.6/Linux3.14.8,gate500/-B/private
freshpaths,10/12actualorigins/externalpins/all913beforeafterCURRENTexact at root
readbackBEFOREHFedit. b04/UID1000/networknone/ROrepo; exactowneda75d9db5 inspected
exit0/noOOM/cleanup0. Rootde97b404 verifies fullXML/collection/evidence identities.
Source/testRuff/format/strictmypyPASS; firststaticfailures/intermediates preserved.
Three source-read fixture corrections happenedBEFOREruntime; no runtimeRED/reruns.
StandaloneStageA arithmeticONLY, directDTOuntrusted, no actualsourceclockauth.
StageA/clock/9cashfilesFROZEN. Completedclock183/319 andcash77/81 proofsnorepeats.
NEXTsameclaim actualgoverningowner/sourcehooks/complete69temporal+18preludes with
v4JSON7c00b436/MDdf0bd9f0 design; trustedfinalM0/U/M1 currentU+offset and conservative
upperceiluncertaintyBarClock FROMSTART. Design/readcachepreparationonly currently;
actualENTRYclockrule/compiler/engine/recheck/lifecycle/durability/fullR11gate+
mutations unfinished. CountmetadataUNFIXED/versionedcompatdebt; router unchanged.
UsercontinuousuntilactualcapACTIVE. Checkpointisnotpause; no new lane/memory.

"""
text = before.decode("utf-8")
assert text.count(needle) == 1
assert target.read_bytes() == before
target.write_bytes(text.replace(needle, note + needle, 1).encode("utf-8"))
print("Existing SAME shared-memory updater updated; old bytes preserved")
