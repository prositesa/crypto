from pathlib import Path
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
p = B / "core-runner-author-v1/checkpoint-004-source-fix2-static/CHECKPOINT.json"
assert hashlib.sha256(p.read_bytes()).hexdigest() == "39d6061e6bb848a690e001bf89a08964a33e710c6740f4e9c4976f6012fd20a3"
agents = W / "AGENTS.md"
t = agents.read_text(encoding="utf-8")
rule = "- When a retained native entrypoint dispatches through replaceable owner/helper methods, include those defining methods in the same identity capsule. An unchanged public entrypoint does not qualify its dynamic selectors; test substituted helpers with zero native calls and restoration with the actual original path.\n"
assert rule.strip() not in t
agents.write_text(t.rstrip() + "\n\n" + rule, encoding="utf-8", newline="\n")
ledger = W / "docs/spec/mistakes-ledger.md"
t = ledger.read_text(encoding="utf-8")
title = "### 2026-11-13 Codex / Phase6: complete native method capsules and cleanup all owned rows"
assert title not in t
ledger.write_text(t.rstrip() + "\n\n" + title + "\n\n"
    "Before runtime, source inspection found that retained public producer entrypoints dynamically invoked "
    "three unpinned defining helpers, and new current-status retirement could fail before original Runtime "
    "cleanup or stop Owner.close at its first row. Preserved original source003/69b4 remains incomplete. "
    "The narrow source2 repair pins the defining helpers in the same native capsule, attempts every owned "
    "current row, retains the first error and always executes the original Runtime cleanup. Source00439d6 "
    "Runtime59cf/ownercf421 has exact inverse53a06156 and canonical Ruff/format/strictMypy2 PASS242a6d35; "
    "all old _one/_probe_current ASTs remain exact. A wrong owner-table anchor refusal occurred after the "
    "Runtime write but before owner write; its exact intermediate evidence was retained, then fresh-scoped "
    "anchoring completed the repair. No executed RED/cure is claimed. New causal substitution/real queued "
    "retirement-I/O/primary-cleanup tests are authored but UNRUN. A further unknown-send broken/debt-retirement "
    "refinement is separately OPEN for the same owner after preservation; do not promote this packet to ready. "
    "Evidence core-runner-author-v1/checkpoint-004-source-fix2-static.\n", encoding="utf-8", newline="\n")
event = {
    "checkpoint": str(p.relative_to(B)).replace("\\", "/"),
    "checkpoint_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
    "source_key": "sources", "evidence": "root-source-fix2-preservation-v1",
    "stage_sources": ["src/trader/sys/service/brain_current_status.py", "src/trader/agent/brain/runtime.py"],
    "extra_stage_files": ["AGENTS.md", "docs/spec/mistakes-ledger.md"],
    "commit_message": "fix(brain): pin native selectors and preserve original cleanup",
    "summary_prefix": "- حُفظ تنفيذSTATUS عند الإقلاع",
    "now": (
        "ANSWER 2026-11-13 TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP SOURCE20 WIP69b4, "
        "THISCOMMIT preserves repair2 cp39d6061e Runtime59cf26da/ownercf421d70 actualRuff-format-Mypy2PASS242a6d35 "
        "(other5Core sources held). Criticalhelperdefinition capsule and allrow/alwaysoriginalRuntimecleanup SOURCEfindings "
        "fixed; originalsource/proofs/anchorrefusal retained, runtimecausalcontrolsUNRUN. No sourcefinding upgradedtoexecutedRED/cure. "
        "NEXT sameCoreauthor afterrelease: unknown-current-send mustlatchbroken andexactcorrelated latecleanreport retiredebt "
        "withoutnewreceipt underbroken admission; actualfailure/retirement control required, no swallow/fakeACK. "
        "Coretests2authored/staticfixing andnewcausal/mixedcurrent/oldconsumer controlsACTIVE, no currentruntime. "
        "RootTimercompanionccfd/a6eRuff-formatPASS/nativeclass-before-oldbool/SID/wholeinverse2c3; actualcurrentinputMypy pending "
        "Coretests finalfreeze, oldRootstatic002RED retained. SBox12FROZENf0da/static12PASS9ebe/76UNRUN, Root62UNRUN/"
        "Rootprimary2b0SOURCEC0/MF32162f allPIN-INVARIANT+7locks/inverse446f held. Source20production authoredNOTaccepted, "
        "ONEindependentintegrated sourcebatch byp6_acceptance_audit actuallyRUNNING; newCoretests2 remainreviewdebt. "
        "Timerfull4A7755PASS/CLEAN488e sourcec990 separateoldinputs, no newunion/default/native/cohort/full6credit. "
        "STARTUPUNHOOKED/VERSIONHELD/actualdirs/Homes/portalCore/TLS/SSE/reader/release/full6OPEN. "
        "Portal8PROPOSAL483771e0 nextafter20freeze/newclaim. Latest54326syncLOCK_HELD/mirrorUNCONFIRMED/no break. "
        "NEXT sameownerfinalsend-debt/controlfix+tests2 seal, integratebatchfindings/static/pre-gate thenrealhealthy-first."
    ),
    "row": (
        "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; "
        "codex/p6-current-status-startup | THISCOMMIT Corefix2cp39d6 staticPASS242a Runtime59cf/ownercf421 preserved, "
        "helpercapsule+allrow/originalcleanup SOURCEfixed/runtimeUNRUN. Sameowner nextunknownsendbroken+debt-only latecleanreport "
        "refinementOPEN/Coretests2static+causal/mixed controlsACTIVE. RoottypedTimerccfd/a6e nativeguard/oldmethodsfixed/Mypyfinalpending. "
        "SBox12f0da/static9ebe/76UNRUN/Root62UNRUN/MF32162f kindsPIN+7locksheld. ONEintegratedsourcebatchACTIVE/newCoretests2reviewdebtOPEN. "
        "Oldc9907755PASS scopedonly; source20/new5+oracle1+consumer1+MF1/c70 NOTaccepted/UNHOOKED/VERSION/default/native/cohort/portal/release/full6OPEN. "
        "NEXT finalCorefix/tests/static/batchreview/pre-gate/healthy thenPortal8proposal. |"
    ),
    "summary": (
        "- حُفظ تنفيذSTATUS عند الإقلاع وربطCore والمشغّل والخزنة. حُفظ إصلاح تثبيت مصدر التحقق وإكمال تنظيف الموارد، "
        "والمراجعة المتكاملة وضوابط فشل النقل قيد الإكمال قبل التشغيل. نجاح التوقيت٧٧٥٥ محفوظ؛ البوابة والراوتر والقبول الكامل للمرحلة٦ باقية."
    ),
}
out = R / "_wf/codex-01a187fc/startup_source_fix2_event_20261113.json"
assert not out.exists()
out.write_text(json.dumps(event, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(str(out))
