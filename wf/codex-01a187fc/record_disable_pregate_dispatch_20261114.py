"""Record exact frozen source, source-only review and original pre-gate dispatch."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-disable"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "portal-http-runtime-next-v1/disable-pregate-preparation-v1"
process = json.loads((B / "portal-http-runtime-next-v1/disable-current-pregate-v1/PROCESS.json").read_text(encoding="utf-8"))
now = datetime.now(UTC).isoformat()
value = f"ANSWER {now} TO ROOT / CODEX-P5: PORTALDISABLE7 FROZEN CURRENT; Draft197 OPEN/DRAFT, sourcecommit627d5cdaa4b5cbd5e17cedc75e9573073a973443 thenHF-only carrier666535529600c3b90718638ba22c14b59cd53d60/Tb2caec98f996309613076fee7ad20febec41bdb3/count2543, clean/pushed/remoteverified. CP024f5344 pins exactsource7; whole7 staticPASS2452744c/proof95356586/inverse7338b607/rawdelta9cdf6373 preserves original measured12 and old52business/oldCore/read/security+same19/13mutant payloads. Root independent final7 source-only reviewd580c537 CLOSED0: empty writeclosure mapsHeld; original replyclasses rechecked aftercleanup and beforeHTTP classification. New54cases HTTP42/arch12 ALLUNRUN; no runtime/native/fullphase IR credit. Root owns taskGit/index/HF records-only/source7HOLD; SBox read-only next earlyhealth preflight only, no new sourceclaim. CURRENT original3da preGate dispatched same666/Tb2ca/all2543 detachedp6-disable-current-pg2543/host18643/workflowPID{process['workflow_pid']}/actualpregatePID{process['pregate_pid']}, source beforeafter qualification pending terminal. Countguard-only661acaf derived after actual committed metadata2543/protectedNAMEabsent; original3da/845/capture unchanged, no base/scope/timeout waiver. NEXT actualPGterminal then validated healthy1 (selector in disable-healthy1-preparation-v1) before remainingnew/changed/affected scope; no ordinarypassed-check replay. Source reviewer preparation guessedpath/fixedtest_app dependency omissions preserved workflow-only; source/selector/gate untouched until corrected qualification. Only one fixed original HUMAN provider.disable/currentSHA/currentDevice+hashCSRF afterpeer/no-await/frame; validrefusal409/current-applied200, unknownnotACK/no retry. Native1001/1002/1003/pristineclosure/cohort/defaultTLS/otherconsumers/VERSION/gates/finaltrainIR/verifiedmerges/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8/no paid/LIVE/router act; P5appIMAGE.3 separateowner. Originalsync56810LOCKHELD1/no lockbreak/deletionwaiver/fullmirrorcredit."
row = "| P6 paired provider disable consumer | RootCodex01a1d35d-6f16 / source7HOLD +RootTaskGitHF / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | Finalsource627d/HF666535/Tb2ca/2543/CP024f5344; static7PASS2452744c and Rootsource-only CLOSED0d580. New54 UNRUN/old52+19/13held. Original defaultPG RUNNING host18643 onSAME666; actualsource identity pendingterminal. NEXT healthy1 thennew/changed/affected; native/default/phaseIR/gates/merge/release/full6 OPEN. |"
summary = "- نجح ربط البوابة في الجزأينA وB بـ١٢٥٣٦ اختبارًا لكل جزء، وHTTP٥٢ والمعمارية٢٢ عبر إيصالين. الفحص الأوسع لـHTTP جارٍ وأظهر علامة فشل دون نتيجة نهائية أو سبب مثبت. مصدرVERSION في١٩٦ وضوابطه غير مكتملين. حُفظ مصدر التعطيل في المسودة١٩٧، ونجح فحص ملفاته السبعة وأُغلقت ملاحظتا مراجعة المصدر؛ بدأ فحصه الأصلي على النسخة المحددة قبل تشغيل أول حالة. الحالات الجديدة٥٤ غير مشغّلة، والقبول الكامل٦ مفتوح."


def run(worktree, *args):
    return subprocess.run(args, cwd=worktree, check=True, capture_output=True, encoding="utf-8").stdout.strip()


results = []
for worktree, branch in ((W, "codex/p6-portal-disable"), (R, "main")):
    assert run(worktree, "git", "diff", "--cached", "--name-only") == ""
    head = run(worktree, "git", "rev-parse", "HEAD")
    file = worktree / "docs/HANDOFF.md"
    before = file.read_bytes()
    lines = before.decode("utf-8").splitlines(keepends=True)
    nl = "\r\n" if b"\r\n" in before else "\n"
    def replace(predicate, text):
        found = [i for i, line in enumerate(lines) if predicate(line)]
        assert len(found) == 1, found
        lines[found[0]] = text + nl
    replace(lambda s: s.startswith("ANSWER ") and "PORTALDISABLE7 " in s, value)
    replace(lambda s: s.startswith("| P6 paired provider disable consumer |"), row)
    replace(lambda s: s.startswith("- نجح ربط البوابة في الجزأينA وB") or s.startswith("- نجح فحص ربط البوابة في الجزأينA وB"), summary)
    if worktree == R:
        replace(lambda s: s.startswith("ANSWER ") and "PHASE6 FULL CLOSURE CURRENT OPEN;" in s,
            f"ANSWER {now} TO ROOT / CODEX-P5: PHASE6 FULL CLOSURE CURRENT OPEN; RootCodex01a1d35d-6f16/win-naji. Priority196VERSION29 controls/static/source corrections then197Disable7 currentPG/healthynew/affected, while195originalNORMAL66A SAME845 RUNNING/Fobserved/no terminalcause/Bconditional actualGREEN. Portal19412536PASS/CLEAN each64A/B on0ab retained originalHEADs, doccarrier964453 unchangedsource45; old Current54RED/failed23repair and all prior bounded component receipts retained under exactownrows, no replay/retagging. Disable197 final7CP024f5344/current666535/Tb2ca/all2543/static7PASS2452744c/RootsourceC0d580 closes both sourcefindings, ALLnew54UNRUN; currentoriginaldefaultPG host18643 running, Root taskGitHFlease. Version196 publishedWIP55a20/source26 whileauthor completes29/strictsourceclosure/genuinecontrols/static, no finalC0/runtime/native reader8 releasecredit. SBox READONLY earlyhealth producer/consumer preflight active withoutsourceclaim. Required earlyL12health/marketSSE/Arabicassets/basicB11account-settings-signin consumers/nativeIMAGE-SI9actual1001-1003/cohort/defaultTLS/errorredaction/canary/mutations/requiredwholegates/onefinalintegratedbatch/currentmaincarrier/nativeA-B/verifiedmerges/release/deploy/HFmemory OPEN. P9producer/P17fullReact originalowners+shareddependencies explicit/no blankettransfer. RealaccountsBLOCKEDuntilP7P8acceptancestep; no earlysigninask/fakeGREEN/paid/LIVE. P5Root01a1d35d-362d ownsappIMAGE.3window, no P6 nativeact. Sync56810+51615LOCKHELD1,20616partial0/refused18448deletions no waiver/lockbreak/fullmirrorcredit; named4publicresults byteverifiedonlyatobserved3be11df5. Selected GitHubreference14cases/16selectors/28captures retained REFERENCE_ONLY with actualnative/deferredcapture obligations OPEN, no scopefreeze/newframeworkadoption.")
        replace(lambda s: s.startswith("| Phase 6 full closure (then 7, then 8) |"),
            "| Phase 6 full closure (then 7, then 8) | RootCodex01a1d35d-6f16 / win-naji; P5 separate01a1d35d-362d | OPEN. Portal64A/B12536each retained; HTTP66A sameprocess RUNNING/F/no terminalcause. VERSION196 source29+controls/static WIP; Disable197 final7/staticPASS/sourceC0/new54UNRUN/currentPG18643. NEXT healthynew/affected, earlyconsumers/nativeIMAGEcohort/defaultTLS/requiredfullgates/finalintegratedreview/currentmain/verifiedmerges/release/deploy/HFmemory. RealaccountsBLOCKEDP7P8; P9/P17 exactowners/shareddependencies explicit. |")
    after = "".join(lines).encode("utf-8")
    assert run(worktree, "git", "rev-parse", "HEAD") == head and file.read_bytes() == before
    file.write_bytes(after)
    run(worktree, "git", "diff", "--check", "--", "docs/HANDOFF.md")
    run(worktree, "git", "add", "--", "docs/HANDOFF.md")
    assert run(worktree, "git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
    run(worktree, "git", "commit", "-m", "docs: record preserved disable source and original pre-gate dispatch")
    run(worktree, "git", "push", "origin", branch)
    results.append({"branch": branch, "head": run(worktree, "git", "rev-parse", "HEAD"), "before_head": head, "handoff_sha256": hashlib.sha256(after).hexdigest()})
(E / "DISPATCH_RECORD.json").write_text(json.dumps({"at": now, "frozen_source": "666535529600c3b90718638ba22c14b59cd53d60", "host_session": 18643, "process": process, "commits": results, "source_mutated": False}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(results))
