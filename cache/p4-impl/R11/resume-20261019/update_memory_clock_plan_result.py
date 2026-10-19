"""Add current actual clock result to SAME existing shared memory updater."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
target = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before = target.read_bytes()
expected = json.loads((HERE / "shared-memory-inplace-clock-plan-claim.json").read_bytes())["updater_sha256"]
assert hashlib.sha256(before).hexdigest() == expected
with (HERE / "clock-plan-history/update-memory-before-clock-plan-result.py").open("xb") as stream:
    stream.write(before)
needle = "CURRENT 2026-10-19T22:"
text = before.decode("utf-8")
assert text.count(needle) == 1
at = text.index(needle)
note = f"""CURRENT {datetime.now(UTC).isoformat()} supersedes olderstatus. SAME R11/claim/Claude memory.
Clockplan source40f7e345/684ceb15/test6c929d03 implemented AFTER5acclaim+sync and
rootAPIadopt7453ed2c (6579/762 fullrootpeerread/all24pins). ALL65oldclockfunctions
BYTEexact+entireoldd08ASTexact removingONLYClockBracketRead/SystemClock.read_bracket;
rootindependent0c5a5249 proves finalflatcallgraph+23otherpins. DirectnativeM0/U/M1,
exactbadtypes/reverse/nativeexceptions no successfulpartial. Compilerstrictcomplete
originalsnapshot/read/dependency; fullorderedhealthreasoncomponent, exactrank/interior
better rows/p0/Q/>Q; requiredSAMEREFmask ifconsumed. FinalONLYflatcopiedints/read,
no oracle/model/codec/provider/hostcalls. ActualU+offset/ceilUPPERuncertainty outputs;
lazyACTUALfloatbranches preservehugeunconsumed success/actualconsumed overflow.
DirectDTOuntrusted, mathstableNO_TRADEnotENTRY/no chronology/newBarClockrange grant.
FIRSTONLYWindows94PASS0.20s=85new+9oldcore, command0/noerror/fail/skip/deselect;
FIRSTONLYLinux98PASS23.35s=same94+4exactarch. Rootactualb38cd806 ALL915beforeafter/
CURRENTexact22:46:42.321588UTC andpeer22:47:34.924647UTC BEFORErootHFedit.5pins/
4Win+5Linuxorigins,Win3.14.6/Linux3.14.8/gate500/-B/privatefreshpaths,b04UID1000/
networknone/ROrepo. Winb24c63a8 receipt5673b7b1/XML05a11132; Linux19f6a3de receipt
d4dca3ad/imports5ff25559/XML6ad6ab73; exactowned15841a77 exited0/noOOM/inspect+
exactIDrm0. Source/testRuff/format/strictmypyPASS; initial5source/16teststyle findings
andfirstcandidates preserved/repairedbeforefirst runtime. Prerunpolicyfixture after
viewconstructor, actualdefaultdrift100 vs explicit0, realinput/outwardalias and
maxAgeequality/+1/negative controls corrected; NO product/default/moneylimit change.
No repeatold319clock/60StageA/81cash. No runtimeRED/rerun/fullR11gate/deployment.
StageAe2bde7df selective58/58EXACT main e2bde7df/sync-stateb51e22a7 includesactual
SAME2notes/finalpeer2c54/eb35 and57Win/60Linux rootde97. Full69prerequisitemap6f27/
d8d rootFULLread/independentread, oldb03/7777 preserved;69INCLUDES18P (categories,
notconstantclauses), P03DAY_NS/K06lazy precision corrected. T14 alwaysBNcostlast,
P13kelly_cap; no actual completecertificate. CurrentALLsource/testfiles FROZEN.
NEXTsameclaim actualjoinedowner/collector/producerhooks and originalPhase3quality
time provenance: run_passM0 then laterhostU405 are distinct; cannot stamp laterU as
exactM0UTC or restampoldverdictduringcollection. Preserve legacy splitfloorpresent_ms.
ActualinitialUPPERBarClock beforederive+StageA and pervenueclock_usable producer still
needed; signing/LagMonitor usabilitynotentry. Governingpubliccaptures/writers SAME
repositorylock/root, full69actualclauses/invocations, engine/recheck/lifecycle/
durability/fullR11gate+mutations unfinished. CountmetadataUNFIXED/versioneddebt.
Latestnormal5acsync routerSSHtimedout afterpreviousknown5drift, no newhealth/deploy;
nextsynccheckslink. ContinuousuntilactualcapACTIVE, checkpointnotpause/newlane.

"""
assert target.read_bytes() == before
target.write_bytes((text[:at] + note + text[at:]).encode("utf-8"))
print("Existing shared memory updater changed in place; old bytes retained")
