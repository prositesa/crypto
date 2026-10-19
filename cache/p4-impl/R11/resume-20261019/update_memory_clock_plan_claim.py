"""Record same-claim clock ownership and latest real sync in the existing updater."""
from datetime import UTC, datetime
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
target = ROOT / ".cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py"
before = target.read_bytes()
expected = json.loads((HERE / "shared-memory-inplace-stage-a-result.json").read_bytes())["updater_sha256"]
assert hashlib.sha256(before).hexdigest() == expected
folder = HERE / "clock-plan-history"
folder.mkdir(exist_ok=True)
with (folder / "update-memory-before-5acaa30f.py").open("xb") as stream:
    stream.write(before)
needle = "CURRENT22:23UTC supersedes olderstatus."
note = f"""CURRENT {datetime.now(UTC).isoformat()} supersedes olderstatus. SAME R11/claim/Claude memory.
Clockplan exactownershipCLAIM5acaa30f committed+normalSYNC COMPLETE beforecode.
RouterONLY clock.py(addClockBracketRead+SystemClock.read_bracket,allolddefsunchanged)
andNEWclock_plan.py; recorderONLYNEWtest_clock_plan.py; venuespeer; rootHF/memory/
Git/sync/checks. SourceeditingstillWAITINGfiniteAPIroot+peeradoption; draftwritten
clock-plan-api.json/.md. Actualscalarprecompileronly, directplanDTOuntrusted; no
ENTRY/actualsourcehealth/fulltemporalpermission. Preserve fullselectedorderedreason
component; requireddependencySELECTED_BRANCH orSELECTED_BRANCH_AND_USABLE_SET;
setmodepreservesREFERENCEexactmask too, notjustfinalstability. Finalcheckeronly
flatintegerrows; actualU+offset/upperceiluncertainty; lazyactualfloatbranches preserve
unconsumedhugeintsuccess; no newrange/drift/bigint/latencycap orreferencechronology.
ProposedfocusedWindowsnewtest+9oldcoreclockfunctions/Linuxsame+4tripwire;915inputs,
no repeat319clock/60StageA/81cash absentconcretereason. Source/testnotexecutedyet.
StageAe2bde7df selective58/58EXACT atmain e2bde7df/sync-stateb51e22a7 includesactual
SAME2notes+finalpeer2c54fdc0/eb354586 andactual57Win/60Linux rootde97b404 proofs.
No wholecachemirrorclaim; stateexclusions3949unchanged. Latestnormal5acsyncup5,
conflicts0; routerSSH172.31.0.2:22 TIMEDOUT afterpriorreachable/known5drift. No new
routerdeployment orfreshhealthclaim; codeworkcontinues andnextsyncwillchecklink.
Actualgoverningroot/hooks/publiclockedcaptures/entryclockmapping/complete69rows
INCLUDING18Ppreludes/StageAupperclockjoin/engine/recheck/lifecycle/durability/
fullR11gate+mutations stillunfinished. Countversion/routerpriorREDdebtsunchanged.
UsercontinuousuntilactualcapACTIVE; samecanonicalcheckout/main/no newmemory/lane.

"""
text = before.decode("utf-8")
assert text.count(needle) == 1
assert target.read_bytes() == before
target.write_bytes(text.replace(needle, note + needle, 1).encode("utf-8"))
print("Existing memory updater changed in place; prior bytes retained")
