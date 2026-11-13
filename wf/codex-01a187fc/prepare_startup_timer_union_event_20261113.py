from pathlib import Path
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-timer-union-typing-companion-v1"
name = "src/trader/sys/service/brain_canary_schedule.py"
raw = (W / name).read_bytes()
sha = hashlib.sha256(raw).hexdigest()
assert sha == "a6e215c686018932fc702dcad34cfb34fff7da04b771ff51f7dea0f6c3cf935f"
cp = E / "CHECKPOINT.json"
assert not cp.exists()
cp.write_text(json.dumps({"sources": {name: sha}, "scope": "EXPLICIT_NATIVE_TYPING_COMPANION_NO_RUNTIME_CLAIM"}, indent=2) + "\n", encoding="utf-8", newline="\n")
agents = W / "AGENTS.md"
text = agents.read_text(encoding="utf-8")
rule = "- When a shared native container gains a new closed family, a boolean validation helper does not narrow its callers statically. Before old-only fields or calls, require the exact original native class explicitly; retain the original pointer/provenance fence and qualify a genuine new producer plus the original old path. Never cast a new family into the old shape or invent a SID to satisfy the consumer.\n"
assert rule.strip() not in text
agents.write_text(text.rstrip() + "\n\n" + rule, encoding="utf-8", newline="\n")
ledger = W / "docs/spec/mistakes-ledger.md"
text = ledger.read_text(encoding="utf-8")
title = "### 2026-11-13 Codex / Phase6: bool family checks do not narrow legacy callers"
assert title not in text
ledger.write_text(text.rstrip() + "\n\n" + title + "\n\n"
    "After the legitimate new Runtime completed-receipt union, Root strict Mypy5 reported two imported errors "
    "at the unchanged Timer consumer (session_id and _consider). Original _old_receipt already exactly rejects "
    "the unsupported family at runtime; a bool method cannot communicate that narrowing to the compiler. "
    "Root claimed the one-function companion in69b4 before editing, then added the original native "
    "_CompletedStatus class guard before the unchanged bool/pointer fence and SID access. Whole-byte inverse "
    "restores2c3ed73b; every other Timer method, original _one/_probe_current, business and tests remain exact. "
    "Sourcea6e215c6 Ruff/format PASS; current-import Mypy and genuine-current plus original-old consumer controls "
    "remain pending the complete Core source/test freeze. No runtime failure was manufactured, no family cast "
    "or fake SID/new paid admission added, and sourcec990 full4A7755 stays tied to its original inputs. "
    "Evidence root-timer-union-typing-companion-v1; original Root static-002 RED retained.\n", encoding="utf-8", newline="\n")
event = {
    "checkpoint": str(cp.relative_to(B)).replace("\\", "/"),
    "checkpoint_sha256": hashlib.sha256(cp.read_bytes()).hexdigest(),
    "source_key": "sources", "sha_format": "string",
    "evidence": "root-timer-union-typing-preservation-v1",
    "extra_stage_files": ["AGENTS.md", "docs/spec/mistakes-ledger.md"],
    "commit_message": "fix(brain): narrow the original receipt before legacy canary access",
    "summary_prefix": "- حُفظ تنفيذSTATUS عند الإقلاع",
    "now": (
        "ANSWER 2026-11-13 TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP SOURCE20 WIP69b4 preserved, "
        "THISCOMMIT adds onlyRootconsumercompanion a6e215c6 in _consume_provider: explicit native_CompletedStatus "
        "beforeunchanged_old_receipt/pointer/SID, wholeinverse2c3 exact/allotherTimerfunctions/tests/businessfixed. "
        "Claim69b4 beforeedit, Ruff-format1PASS; MyPyRoot2 originalbool-unionnarrowingRED retained, actualcurrentinput "
        "Mypy/genuinecurrentproducer+oldconsumer controls pendingCorefinalfreeze, no runtimebug/cureclaim orfakeSID/dispatchgrant. "
        "Core7cp6e29/static7PASSed5 andSBox12f0da/static12PASS9ebe/MF321 sourceWIP69b4 retained, "
        "Corehelpercapsule+allrowcleanup findingssameauthor ACTIVE/newCoretests2authored/staticfixing. "
        "SBox76+Root62 testsALLUNRUN; actualdefiningowner/full20review pending. Rootprimary-close2b0SOURCEC0 retained. "
        "MF321 only11FILEsha+new2FILE/inverse446f/allPIN-INVARIANTkind/order+all7locks held. "
        "Timeroldsourcec990 originalfull4A7755PASS/CLEAN488edef2 retained, notnewunionacceptance. "
        "No current20runtime/default/native/cohort/phaseacceptance; no tests/gates untilcoherentfinalfreeze. "
        "STARTUPUNHOOKED/VERSIONHELD/actualdirs/Homes/portalCore/TLS/SSE/reader/release/full6OPEN. "
        "Portal8proposal483771e0 nextAFTER20freeze/newclaim. Latest54326syncLOCK_HELD/mirrorUNCONFIRMED/no break. "
        "NEXT sameauthorCorecapsule/cleanup+tests2 seal, integratedbatch20review/pre-gate thenrealhealthy-first."
    ),
    "row": (
        "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; "
        "codex/p6-current-status-startup | SOURCE20WIP69b4 preserved; THISCOMMIT Roottypedconsumer1 a6e/nativeclassguard "
        "beforelegacySID/oldpointerfence, inverse2c3/allotheroldTimerbusiness/testsfixed/RuffformatPASS; "
        "Mypycurrentinput/genuinecurrent+old controlsPENDING/Coretests2active. Corehelpercapsule+cleanupSOURCEfindings "
        "sameauthorACTIVE; Core7ed5/SBox12f0da9ebe staticpasses preserved/notfinalcurrent acceptance. "
        "Root62/SBox76ALLUNRUN/MF321kindPIN+7lockshold. OldTimerfull4A7755/CLEAN488e separateoldinputs. "
        "Source20/new5+oracle1+consumer1+MF1/c70 incompleteUNHOOKED/default/native/cohort/portal/release/full6OPEN. "
        "NEXT Corefix/testfreeze/batchreview/pre-gate/healthy thenPortal8proposal. |"
    ),
    "summary": (
        "- حُفظ تنفيذSTATUS عند الإقلاع وربطCore والمشغّل والخزنة واختباراته الأولية. "
        "حُفظ تصحيح توافق مستهلك التوقيت مع نوع البيانات الجديد، وتُستكمل حماية الإغلاق وضوابطCore قبل التشغيل. "
        "نتيجة التوقيت٧٧٥٥ محفوظة؛ البوابة والراوتر والقبول الكامل للمرحلة٦ باقية."
    ),
}
p = R / "_wf/codex-01a187fc/startup_timer_union_event_20261113.json"
assert not p.exists()
p.write_text(json.dumps(event, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(str(p))
