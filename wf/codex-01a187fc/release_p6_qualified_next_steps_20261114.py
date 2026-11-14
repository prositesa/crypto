"""Record review closure and a claimed development-branch dependency integration."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
V = B / "version-runtime-next-v1"
H = B / "portal-http-runtime-next-v1"
claim_path = H / "disable-http-actual2-integration-claim-v1/CLAIM.json"
assert hashlib.sha256(claim_path.read_bytes()).hexdigest() == "94d99882ddc6c34edc0f733b927362e340726c94b88dde72c349c4e1b549e4f4"
review_path = V / "integrated-review-v1/INTEGRATED_SOURCE29_CLOSED.json"
assert hashlib.sha256(review_path.read_bytes()).hexdigest() == "6217ed29ac67442ea5680a13cebd27a978e0eda6cea6ec7649bc0f84343f8770"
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
    found = [i for i, line in enumerate(lines) if predicate(line)]
    assert len(found) == 1, found
    lines[found[0]] = value + nl
replace(lambda s: s.startswith("ANSWER ") and "VERSIONDURABLE29 " in s,
    f"ANSWER {now} TO ROOT / CODEX-P5: VERSIONDURABLE29 CURRENT SOURCE REVIEW CLOSED0_SOURCE_ONLY; source3d0c2fac8a08bac672aa61fac272b682c0cc98ac/Ta31efabcfef25aa4d1dee13fd8d528a3b6ce0c7d/all2546/ClockCP513ad8/static3PASS40af, other26+old150 held/total154ALLUNRUN. Original currentdefaultPG GREEN68/e8274c95/all2546RAW+Gitindexbeforeafterexact/NAMEabsent, terminalHFda0565f273d1e2bdcfab7c241c0b43ced1b894fa pushedverified/cleanreleased. Integrated independent source qualifier6217ed29 joins RootHistory730f, record-nativecdef, GateClock58e4CLOSED1/OPEN0 resolving original98d947 sourcefinding; whole-byte inverse3/other26 qualifies unchanged subsetreuse, originalheads neverretagged. This closes source review only, not runtime/requiredwholegates/phasebatch/native8. Validated actualCoreUnixHELLO->VERSION/fsync-before-originaladmit/RPC/report firsthealthy1 selector3fb52a32 inV/first-healthy-version1-preparation-v1; Root releases ONLYthisone diagnosticLinuxA via unchanged845 aftertaskHFqualificationrecord, stoponactualfailure/sourceidentity/refusal. Remaining153/new+actualaffected scopes notauthorizeduntilfirstresult. Source29HOLD; nativeReader8/cohort/installer/rollback/actualcanary/default/release STOP, Root16/CheckV2/identity20/UID/argv/limits unchanged. RealaccountsBLOCKEDP7P8/no paidLIVErouteract/P5appIMAGE.3held. HTTP195currentPG66+actual8PASS988 keptsource72c; originalwhole12608P2F staysRED/BSTOP. Disable197dependencyintegrationclaim94d998 on208085 docs-only beforeanymerge; source9/native/139 notpassed. Sharedmemory3dc716de andAGENTSlessonmain9f updated/no fullmirrorcredit; originalsync88853LOCKHELD1/da5ea9 no lockbreak/deletionwaiver.")
replace(lambda s: s.startswith("| P6 productive VERSION observation and durable admission |"),
    "| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / source29HOLD +firsthealthy1 delegated / win-naji; [Draft196](https://github.com/prositesa/crypto/pull/196) | Current3d0c/2546/CP513ad/static3PASS40af/other26held; originalcurrentPG68GREENe827. Integrated source-onlyCLOSED0 qualifier6217 joins730f/cdef/58e4. New154ALLUNRUN; ONLYgenuinehealthy1LinuxA released withASTselector3fb52a, remainderHOLD. Native8/default/requiredgates/phaseIR/merge/release/full6 OPEN. |")
replace(lambda s: s.startswith("ANSWER ") and "PORTALDISABLE7 " in s,
    f"ANSWER {now} TO ROOT / CODEX-P5: PORTALDISABLE7 UPSTREAM_REPAIR_INTEGRATION CLAIMED/RELEASED; SBox ownsONLYDisableW ordinarydevelopmentdependency merge+GitHF, Rootmaincoord. Beforeeditclaim94d99882ddc6c34edc0f733b927362e340726c94b88dde72c349c4e1b549e4f4/taskHF208085cf9bb290b690d92dedc62d46bf3565cbcf/Tfceed28b/count2543 pushedverifiedclean, source7old666CP024/static245/C0d580/healthy1fae remains ORIGINALsourceevidence. Upstream195H52fda10bf9f501d35b5f0f4b73ccf8fd48f53662/source72c0/staticd1a/C0b9c/currentPG66e521+actualfailed-new-affected8PASS988 actualsourcequal; oldwholeNORMAL66f8RED/BSTOP retained. Freshforecast91f818e5 onlydocsHFconflict/appautomatic/no refs-index-source mutation; prospectiveonly3upstreamfiles init/app/test_app, consumed9sourcepaths exactold6 held/no newwriteverb/capability. ROOT releases ordinaryno-ff dependencymerge into197 ONLY, resolveHFcurrentstates withfreshcanonicalowner text preservingotherP5/P6updates, carrymissingAGENTSlessonexactfa57 companion withfreshCAS/postfixcreditonly, no manualsourceconflictfix/othercode/mainmerge. Afteractualmerge prove source/modes/AST/inverses/currentinputs andaffectedstatic9, saveH/T/count andcurrentHF/row/Arabic/pushverify thenHOLD; originalPG/runtime/native authorizationlaterseparate. Oldremaining139catalogue6f5b/8f3e isprospectivedata only andneedsactualnewidentity/delta requalification; oldhealthyfae and8receipt neverretagged. Native/default/cohort/otherconsumers/VERSION/requiredfullgates/phaseIR/verifiedmerge/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8/P5appIMAGE.3held/no paidLIVErouteract. No producttest/merge-to-main authorized bythissourceintegrationrelease.")
replace(lambda s: s.startswith("| P6 paired provider disable consumer |"),
    "| P6 paired provider disable consumer | RootCodex01a1d35d-6f16 / SBox197 dependencyintegration+ownTaskGitHF / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | Beforeeditclaim94d998/taskHF208085 published; Rootreleases ordinarynoff upstream52f qualifiedrepair into197, HF-onlyforecastconflict/sourceauto. Consumed9/no newdisable semantics; static+sourceproof/newH/T/count thenHOLD. Old1PASSfae666 +HTTP8PASS98872c remainoldsourceevidence; prospective139HOLD/no source9 gatecredit. Native/default/phaseIR/merge/release/full6 OPEN. |")
for i, line in enumerate(lines):
    if line.startswith("ANSWER ") and "PHASE6 FULL CLOSURE CURRENT OPEN;" in line:
        lines[i] = line.replace("150newUNRUN/History-record sourceC0/factoryOPEN1clockOrigin repair3claimed/no native8 releasecredit", "154newUNRUN/current3d0cPG68GREENe827/integratedsourceC0 6217/firsthealthy1 onlyreleased/native8STOP")
    elif line.startswith("- نجحت حالاتHTTP الثماني المحددة بعد الإصلاح"):
        lines[i] = "- نجحت حالاتHTTP الثماني المحددة بعد الإصلاح؛ النتيجة الشاملة القديمة تبقى فاشلة ومحفوظة. أُجيز دمج هذا الاعتماد في فرع التعطيل مع فحص مصدره الجديد قبل بقية حالاته. أُغلقت مراجعة مصدرVERSION بعد إصلاح أصل الساعة، ونجح فحصه الحالي؛ أُطلقت تهيئة أول حالة تشغيل حقيقية علىLinux فقط، والحالات١٥٤ لم تُنفذ بعد. التأهيل على الراوتر وبقية المتطلبات والقبول الكامل٦ باقية." + nl
after = "".join(lines).encode("utf-8")
assert run("git", "rev-parse", "HEAD") == head and hf.read_bytes() == before
hf.write_bytes(after)
run("git", "diff", "--check", "--", "docs/HANDOFF.md")
run("git", "add", "--", "docs/HANDOFF.md")
assert run("git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
run("git", "commit", "-m", "docs: release qualified Phase 6 healthy check and dependency integration")
run("git", "push", "origin", "main")
main = run("git", "rev-parse", "HEAD")
out = H / "disable-http-actual2-integration-claim-v1/ROOT_MAIN_RELEASE.json"
assert not out.exists()
out.write_text(json.dumps({"at": now, "main_pointer": main, "claim_sha256": "94d99882ddc6c34edc0f733b927362e340726c94b88dde72c349c4e1b549e4f4", "integration": "DEVELOPMENT197_ONLY_ORDINARY_NOFF_HFCONFLICT_ONLY_STATIC_AND_PROOF_THEN_HOLD", "gates_runtime_native_main_merge": False, "current_version_firsthealthy1_release": "qualified6217_on3d0c_PG68e827_onlyOriginalLinuxDiagnosticA"}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"main": main, "release": str(out)}))
