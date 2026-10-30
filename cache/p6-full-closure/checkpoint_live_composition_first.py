from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/parallel-closure-20261030/live-composition-adoption"
arch = json.loads((base / "native-first/P6-LIVE-COMPOSITION-ARCH-4df-result.json").read_text(encoding="utf-8"))
assert arch["qualified"] and arch["exit"] == 0
assert arch["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 4}
result = base / "native-first/P6-LIVE-COMPOSITION-FIRST-4df-result.json"
functional = json.loads(result.read_text(encoding="utf-8"))
assert functional["qualified"] and functional["exit"] == 0
assert functional["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 50}
now = "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** Same whole6 first, then7, then8. No Kimi message from this session; other sessions' claims preserved. PR48 source4df8a60a2 adopts actual bootstrap/control lifecycle and Core observed-pin factory SOURCE5, static GREEN; frozen1947/ZIPe5cb7bf8. Actual affected import/scope/encoding architecture B4PASS0other/raw921e94ad; actualfirstnew/affectedfunctionalB50PASS0other/rawcc7243f1, sourceZIPimageheld. Bootstrap uses oneClock/HELLO/session, realACK before control+call tasks, shared cooperative shutdown with UNCONFIRMED debt; oldR7/IR10transport invariants held. Core sameClock reader beforejournal, clears all compiled desired trees and overlays actualobservedpins only; unavailablekeeps admin/model validation but rejectsattach. Source callers now implemented; realper-account HOME/STATUS/canary/logout, actualIMAGEHUMANselection/startupcoordinator caller, approvedbaseline and SI9vault/keyintake/STATE/monotonicpublisher producers remain OPEN. Newdisjoint read-only preflights helperaccountproducer and coreIMAGEcaller RUNNING; no dummyports/defaultmodel/charter. Signedworker owns clockcompat SOURCE4 after actualrouter5.6.3/aarch64 procfs absence of time,time_for_children,timens_offsets, with strictnativeproc/openat2/mount guards and explicitmeasured kernel-global mode only; targetopenat2/P0 unrun. IR09/10 repairB34raw3f7854f8 andIR11 repairB18raw5914561d remain qualified; originalfunctional109P3F682e/slot8F10P39d2 retained. IR12 atomic source82509a17/965ec580 actualnewRoot6PASSabeb5df6 andoldaffectedRoot13PASS43c78981/frozen2f7/1945/ZIPcc1a, realSIGKILL9/singlelink/restart/unsafeHELD; original2F4P941e preserved. SAMEbatchreviewer sees no newfindings on5source and confirmsIR12causalrepair; finalreportpending, no wholephaseacceptance. Prior component proofs and originalfailures remain canonical.cache; do not replay GREEN. CurrentIMAGEclosedcontext23 actualartifact refresh, programwheel/currentSafeBoxofflinepayload, fullauthoritativegates/mutations/currentintegratedreview, verifiedmainmerges, nativeARMroot/UID1001/1120/P0/RO/container checks and requiredrelease/deploy remain OPEN. PR48draft/unready/noauto-merge, source notmergedmain and nodeployment. Latest sync80277LOCK_BUSY respected; normalpushes succeeded, no lockbreak/deletionoverride. NEXT adoptclockafterstaticfreeze, samebatchreview; onlyfailed/new/affected native scope. Then genuineproducers/currentartifacts/acceptance."
rows = {
    "| Phase 6 full closure (": "| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT01a187fc / win-naji; PR48 source4df8a60a2 | Whole6 OPEN. Actual new livecomposition SOURCE5/static +architectureB4GREEN; actualfirstB50PASS0other/rawcc7243f1. IR09/10B34, IR11B18, IR12Root6+13 qualified; originals preserved. Clock SOURCE4 active; accountHOME/STATUS/IMAGEcaller/SI9/baseline producers, target/fullgates/review/merges/release/deploy remain OPEN. |",
    "| P6 actual Core installed pin factory |": "| P6 actual Core installed pin factory | ROOT01a187fc / helperworker / win-naji | Delivered4df8 sourcebrain.py edd0a67f/newtest86bee896; observed catalog uses sameClock/300000 beforejournal, all unobserved desiredpins cleared, typed unavailablekeeps admin/modelvalidation but attachrefuses. StaticGREEN andchangedimports architectureB4PASS; actualnew11+oldaffected3 PASS withinB50. NativeUID1001/realRO/P0 stillOPEN; dependencyclockreader maychange under disjointlease. Accountproducer next is READONLYpreflight. |",
    "| P6 actual runner startup control composition |": "| P6 actual runner startup control composition | ROOT01a187fc / coreworker / win-naji | Delivered4df8 source startup11125a32/controlbed52a70/newtest6daf0f5f. OneClock/session, connectACK first, genuine defaultControlWorker+call tasks, cooperative singlecleanup owner; failure remainsUNCONFIRMED. IR10transport/R7codec and82readonly old files held. StaticGREEN/architectureB4PASS; actualnew19+affected17 PASS withinB50. IMAGEcaller next READONLYpreflight. |",
    "| P6 parallel Core control and account-context relay |": "| P6 parallel Core control and account-context relay | ROOT01a187fc / win-naji; PR48 | Current relaybed52 includes reviewedIR10 fix4ec46da3 +actualbootstrap4df8; sourceURLuserinfo refusal/cancelledrealUnixwriter close preserved. IR09/10actualB34PASS/raw3f7854f8/source40a/1945/ZIP928a. Originalfunctional109P3F682e historicalRED retained. AccountCheck/SignOut genuine executable ABI/CoreSTATUS/canary/per-accountbinding remainOPEN, typedrefusal preserves lackofidentity; no accountREADY invented. |",
    "| P6 parallel IMAGE installed-provider projection |": "| P6 parallel IMAGE installed-provider projection | ROOT01a187fc / signedworker / win-naji; PR48 | Current observedprojection +Corefactory delivered; actualnew43/affectedcontext112PASS567c on47fe historical input; atomicpublish now82509a17 pluspolicy965ec580, actualRoot6+13PASS abeb5df6/43c78981 on2f7. IR11 slot64 Core+IMAGE actualB18PASS5914561d, original8F10P39d2 retained. Signedworker clock4 active underownership81947f3b6, measuredrouterabsence requires strictnativeproc/kernel-global mode, targetopenat2UNRUN. Caller/HUMANselections/helperbarrier and current23fileartifact/target stillOPEN. |",
    "| P6 parallel SI7 charter persistence and authenticated acts |": "| P6 parallel SI7 charter persistence and authenticated acts | ROOT01a187fc / win-naji; PR48 | Currentcharterecc1c3ef/Ledger9751640d/Webcef49171, exactMFhashes/oneSQLDELETE identitygrant+companionguard held. ActualIR09 expiry/audit/device/CAS/replay affected7 plusCore25/MF2 totalB34PASS3f7854f8; originalrealexpiredproposalCOMMIT in109P3F682e retainedRED. Initialapprovedconfirmedbaseline/HUMANlimit/globalcrosskindapprovalbudget/SMTP/SI9confirmedmigration producersOPEN. No baselineinitializer/firstSave or human=true fabricated. |",
    "| P6 IMAGE transport policy and trusted startup budgets |": "| P6 IMAGE transport policy and trusted startup budgets | ROOT01a187fc / win-naji; PR48 | Currentpolicy965ec580 atomicNOREPLACE; budgets unchanged: 5000/300000/30000/32/300000/5000/120000/10000/5000/120000 engineeringvalues. Historicalfd41 B244/raw292e andRootIMAGE12/eea5 +SafeBox21/9776 qualified; originalctimefixturefailure65dd retained. Current2f7 killedpublishRoot6+affected13 PASSabeb/43c; unsafe/legacyaliases stayHELD. Actualcurrent23filecontext/offlinepayload/currentruntime stillOPEN; no replay of unchangedbudgetcases. |",
}
historical = {}
for checkout, prefix in ((repo, "- **P6 integrated startup CURRENT CLAIM"), (root, "- **Phase 6 CURRENT FULL CLOSURE")):
    path = checkout / "docs/HANDOFF.md"
    original = path.read_bytes()
    text = original.decode("utf-8")
    lines = text.splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    historical[str(checkout)] = {"before_sha256": hashlib.sha256(original).hexdigest(), "superseded_now": lines[index], "superseded_rows": []}
    lines[index] = now if checkout == repo else now.replace("- **P6 integrated startup CURRENT CLAIM", "- **Phase 6 CURRENT FULL CLOSURE", 1) + " Canonical pointer only; actual source in PR48."
    for key, row in rows.items():
        positions = [i for i, line in enumerate(lines) if line.startswith(key)]
        assert len(positions) == 1, (checkout, key, positions)
        historical[str(checkout)]["superseded_rows"].append(lines[positions[0]])
        lines[positions[0]] = row
    summary = "- 2026-10-30 (ROOT الحالي): ربط التشغيل وCore محفوظ في4df8؛ نجحت أربعة فحوص معمارية، ونجحت خمسون حالة جديدة ومتأثرة. نجح إصلاح النشر في6حالات ثم13تحققًا متأثرًا، والإخفاقات الأصلية محفوظة. إصلاح توافق ساعة الراوتر والمنتجون الفعليون مستمرون؛ السادسة كاملة مفتوحة ثم٧ثم٨."
    if checkout == repo:
        indexes = [i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):")]
        if not indexes:
            indexes = [next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30:"))]
    else:
        indexes = [i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):")]
    assert len(indexes) == 1
    lines[indexes[0]] = summary
    assert path.read_bytes() == original, "concurrent HANDOFF edit; stop before overwrite"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    branch = "claude/p6-attestd-runkinds" if checkout == repo else "main"
    for command in (["git", "add", "docs/HANDOFF.md"], ["git", "commit", "-m", "docs(p6): record actual live composition checks and current closure debts"], ["git", "push", "origin", branch]):
        subprocess.run(command, cwd=checkout, check=True)
(base / "historical-before-first-native-checkpoint.json").write_text(json.dumps({"historical_only": True, "current_source": "4df8a60a2", "prior": historical}, indent=2) + "\n", encoding="utf-8", newline="\n")
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original = memory.read_bytes()
lines = original.decode("utf-8").splitlines()
index = next(i for i, line in enumerate(lines) if line.startswith("CURRENT2026-10-30 user transfer:"))
lines[index] = "CURRENT2026-10-30 user transfer: " + now.split("):** ", 1)[1]
assert memory.read_bytes() == original
memory.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
