"""Current canonical coordination only; independent source review remains open."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
V = B / "version-runtime-next-v1"
cp_path = V / "author-v1/checkpoint-004-source28-frozen/CHECKPOINT.json"
pg_path = V / "pregate-current2546-v1/actual-default-pg-v1/RESULT.json"
assert hashlib.sha256(cp_path.read_bytes()).hexdigest() == "16e4fbbcd20f63c532821d1a03cd06eb5cecdcfe82bb1b996f3653a9195613a1"
assert hashlib.sha256(pg_path.read_bytes()).hexdigest() == "6899a1cc817d98fbea31c03e94091ad78393588ca24a0a9db115b1f1c83418b5"
pg = json.loads(pg_path.read_text(encoding="utf-8"))
assert pg["exit"] == 0 and pg["included_RAW_and_all_metadata_before_after_exact"]
assert pg["git_metadata_count"] == pg["physical_included_count"] == 2546
assert len(pg["actual_affected_paths"]) == 68
now = datetime.now(UTC).isoformat()


def run(*args):
    return subprocess.run(args, cwd=R, check=True, capture_output=True, encoding="utf-8").stdout.strip()


assert run("git", "diff", "--cached", "--name-only") == ""
head = run("git", "rev-parse", "HEAD")
hf = R / "docs/HANDOFF.md"
before = hf.read_bytes()
lines = before.decode("utf-8").splitlines(keepends=True)
nl = "\r\n" if b"\r\n" in before else "\n"
def replace(predicate, value):
    indexes = [i for i, line in enumerate(lines) if predicate(line)]
    assert len(indexes) == 1, indexes
    lines[indexes[0]] = value + nl
replace(lambda s: s.startswith("ANSWER ") and "VERSIONDURABLE29 " in s,
    f"ANSWER {now} TO ROOT / CODEX-P5: VERSIONDURABLE29 FROZEN SOURCE28/29; Draft196 source72f4985dd6407086e76069b5bfa096630cccd2ba/T75b1d4a85dd8ec15c05d8a49c91eb0d279887e9c/actual2546, all29Gitblobs exactCP00416e4fbbc/query byteheld. Whole28Python Ruff/format/strictMypy PASS89ab99c9; new44functions150literalcases ALLUNRUN, originalCore32fn60businesscases AST held and native6/legacy22/17goldens/inverses recorded. Original unchanged3da DEFAULT current-source PG TERMINAL GREEN68/all2546RAW+Git/indexmetadata beforeafterexact/protectedNAMEabsent, RESULT6899a1cc/BEFOREAFTER4d461f66/no overrides; sourceHEAD remains72f498, terminalHf f1d71057136921371c1c96a6f0c71e50f2f72b14/cleanpushedverified. Source+taskGitHF returnedRoot HOLD, no retainedjobs/native/runtime. Independent integrated source review OPEN: RootHistory/parser/event/durablebeforeadmit/publisher subset, Gate actualfactory/nativehold-retirement-clock edge, newnonAuthor record/nativepurpose/legacy subset; no selfC0 or automaticruntime fromPG. Currentowner/history code1originalsameRuntime/Server/Journal/Clock viais, original3transitionrefs/permanentevent consumption fsync afteractualpublisher16 but BEFORE unchangedadmit/outbox/firstsend; runtimefailures/Clock/sourcehelper substitute controlsUNRUN. Earlier CP0023sourcefindings fixed inCP004 proposal, currentdelta reviewedbeforeacceptance; originalfailedstatics retained. Root16/CheckV2four/identity20/UID/argv/limits/grants fixed; reader8/pair27 firstUNSHIPPED/nativecohort/installer/rollback/actualcanary STOP. NEXT close current precise source findings with actual causalcontrols then firstgenuineLinuxhealthy and uncollectednew/affected, not replayoldGREEN. HTTP195actualNORMAL66RED12608P2F inSBoxrepair3files/init-app-testappend afterclaim2806+measuredf3f49/pushedamendf3cd8, no oldtest/grant/hygwaiver; Disable197firsthealthy1PASSfae/remainingHOLDuntilsharedinputfixintegrated/newsource. Earlyhealth2e46 readonlypreflight/no claim. Native/default/earlyconsumers/finaltrain/requiredwholegates/onephasebatchIR/verifiedmerges/release/deploy/HFmemory/full6 OPEN, realaccountsBLOCKEDP7P8/no earlysigninask/paidLIVErouteract. P5appIMAGE.3 held. Latestoriginalsync59083LOCKHELD1/no lockbreak/deletionwaiver/fullmirrorcredit; source/docs ordinarypushesverified.")
replace(lambda s: s.startswith("| P6 productive VERSION observation and durable admission |"),
    "| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / source29HOLD +Rootcoord / win-naji; [Draft196](https://github.com/prositesa/crypto/pull/196) | SOURCE72f498/T75b1/2546/CP00416e4; changed28staticPASS89ab/queryheld. OriginaldefaultPG GREEN68/2546exact6899a1cc, terminalHf f1d710/cleanreleased. New150UNRUN; independent source batch OPEN acrossRoot/Gate/nonAuthor records. Native reader8/cohort/installer/rollback/canary/requiredgates/merge/release/full6 OPEN. |")
for i, line in enumerate(lines):
    if line.startswith("ANSWER ") and "PORTALHTTPRUNTIME ACTUAL2 REPAIR CLAIM;" in line:
        old = "Author SOURCE NOT STARTED until pushedclaims/originalsyncinvoked/Root release; authorowns onlyHTTPtaskGitHF afterrelease"
        assert old in line
        lines[i] = line.replace(old, "Author minimum3 source ACTIVE afterpushedbeforeeditamendf3cd8b9/f3f49b72: init/app/test_app only; originalfactory3/security/architecture/old52+safeoperand2 fixed, appended2functions3genuineinitcases authorized. Originalsync59083TERMINALLOCKHELD1/no waiver. Authorowns onlyHTTPtaskGitHF/source3, Rootmain/review")
    elif line.startswith("ANSWER ") and "PHASE6 FULL CLOSURE CURRENT OPEN;" in line:
        old = "Version196 publishedWIP55a20/source26 whileauthor completes29/strictsourceclosure/genuinecontrols/static, no finalC0/runtime/native reader8 releasecredit"
        assert old in line
        lines[i] = line.replace(old, "Version196 frozen28/source29CP00416e4/72f498/all2546/static28PASS89ab/originalPG68GREEN6899; 150newUNRUN/currentindependentreviewOPEN/no native8 releasecredit")
    elif line.startswith("| Phase 6 full closure (then 7, then 8) |"):
        lines[i] = line.replace("VERSION196 source29+controls/static WIP", "VERSION196 frozen28/staticPASS/PG68GREEN/new150UNRUN/IRopen")
after = "".join(lines).encode("utf-8")
assert run("git", "rev-parse", "HEAD") == head and hf.read_bytes() == before
hf.write_bytes(after)
run("git", "diff", "--check", "--", "docs/HANDOFF.md")
run("git", "add", "--", "docs/HANDOFF.md")
assert run("git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
run("git", "commit", "-m", "docs: record frozen VERSION source and actual green pre-gate with open review")
run("git", "push", "origin", "main")
print(json.dumps({"main": run("git", "rev-parse", "HEAD"), "source": pg["head"], "review": "OPEN", "runtime": "UNRUN"}))
