"""Record the closed deny-only companion before source edits and wire original recovery."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "rpc2-denied-amendment-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
E.mkdir()
claim = {
    "effective_owner": "Same Phase6 c70 STARTUP vertical, audited native clean/debt interoperability prerequisite",
    "baseline_claim": "8d9381870da0ba416037cb3c4ab0ebcce3f7e78a5f90b8c19597398754bed263",
    "source_evidence": "safebox-author-v1/revoked-cleanup-preflight-v1/PROPOSAL.json 88dfb5c0",
    "request": "UNCHANGED exact brain.status-current.request.v2 five fields",
    "positive_reply": "UNCHANGED exact brain.status-current.reply.v2 format/nonce/identity and strict20 identity",
    "new_denial": {
        "format": "brain.status-current.denied.v2",
        "exact_fields": ["format", "nonce", "provider_id", "start_nonce", "check"],
        "check": "EXACT original closed AccountStatusCheckV2/nativeint2 echoed, not string2 request or caller DTO authority",
        "classification": (
            "Only the actual original native current pending+exchange+intent+Session pointer, exact request "
            "provider/account/op/context and HELLO startnonce, same current _sessions Session, original phase "
            "CANCELLING OR UNKNOWN. Data means only this owned operation has no positive admission. "
            "It asserts neither cleanup nor work delivery. Missing/foreign/corrupt/unowned maps remain refusal/HOLD."
        ),
        "transport": "Same native UID1120-before-bytes server / UID1001-before-send client, original4byte/4096cap/nonce/Clock/EOF/no-rights fences",
        "client": (
            "Only exact authenticated closed denial/correlation produces dedicated CurrentStatusDeniedError "
            "defined in existing status_current_wire.py. Pure decoder denial DATA is no permission. "
            "Generic EOF/wrongpeer/timeout/malformed/unknown error remains original failure/HOLD."
        ),
        "postflight": (
            "Catch ONLY that typed authenticated denial AFTER original actual terminal+pipeEOF+HelperSession.close "
            "has confirmed cleanup. Set SAME owned cancel Event as local deny decision and use existing "
            "output_stop CANCELLED; preserve actual original terminal EXITED/time/outputs/hash/code. "
            "Never label Root terminal CANCELLED or assert cleanup from Core denial. No positive parsing/receipt."
        ),
        "preflight": (
            "Before any actual Root launch, typed authenticated denial may set SAME owned cancel Event and use "
            "existing truthful before-start StatusRefusedV2 CANCELLED. No post-start refusal masquerading as no-start."
        ),
        "limits": (
            "Unclassified local account/mount/release/expiry/transport failure may still hold before RPC; "
            "do not broaden that into Core denial. Native cleanup not confirmed is always HOLD. "
            "Positive eligibility and its before/after fences are unchanged."
        ),
    },
    "disjoint_ownership": {
        "Core_author": [
            "src/trader/agent/brain/runtime.py", "src/trader/sys/service/brain_status_current.py",
            "src/trader/sys/service/brain_status_query.py",
            "tests/unit/service/test_brain_current_status.py", "tests/unit/brain/test_current_status_control_worker.py",
        ],
        "SafeBox_author": [
            "src/trader_safebox/attestd/status_current_wire.py", "src/trader_safebox/attestd/status_core_rpc.py",
            "src/trader_safebox/attestd/status_identity_rpc.py", "src/trader_safebox/attestd/status_execution.py",
            "tests/safebox/attestd/test_current_status_context.py",
            "tests/safebox/attestd/test_current_status_native_execution.py",
        ],
        "Root_only": ["src/trader/sys/service/brain.py", "src/trader_safebox/data/MANIFEST.toml"],
    },
    "unchanged": [
        "No new request/endpoint/peer/RootPolicy/helper payload/RunKind/cap/deadline/permission",
        "No status_protocol codec field/code changes or f6b prefix rewrite",
        "No fakeSID/Ready/quota/budget/reset; no native cleanup acknowledgement from denial DATA",
    ],
    "controls": [
        "Actual revoke/disable/switch after genuine admitted helper work, native terminalEXITED+EOF+close, typednegative, both debts retire/no receipt",
        "Actual forward-then-raise UNKNOWN with still usable channel; native proof only at SafeBox, no positive admission",
        "Wrong nonce/provider/startnonce/check/oldSession/missing maps/extra fields/malformed/EOF remain failure",
        "Preflight typeddenial proves no Root launch; postflight lost local/unknown proof remains original HOLD",
        "Original positive frame/nativeflow remains healthy; original V1/goldens/limits unchanged",
    ],
    "status": "CLAIM_BEFORE_SOURCE_EDITS_CONDITIONAL_RELEASE_AFTER_TRACKED_HANDOFF",
}
(E / "CLAIM.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
recovery = B / "root-recovery-wiring-v1"
assert not recovery.exists()
recovery.mkdir()
name = "src/trader/sys/service/brain.py"
p = W / name
old = p.read_bytes()
assert sha(old) == "58c1f6db396ac56242a67b15356baeb91704d9390bbd5b235ec526728e3ddcbe"
a = "        contexts.recover_logins()\n"
b = a + "        contexts.recover_statuses()\n"
text = old.decode("utf-8")
assert text.count(a) == 1
after = text.replace(a, b, 1)
assert after.replace(b, a, 1).encode("utf-8") == old
o = {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(text).body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
n = {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(after).body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
assert o.keys() == n.keys() and all(n[k] == v for k, v in o.items() if k != "production_brain")
(recovery / "BASELINE_brain.py").write_bytes(old)
p.write_text(after, encoding="utf-8", newline="\n")
(recovery / "PROOF.json").write_text(json.dumps({
    "path": name, "before_sha256": sha(old), "after_sha256": sha(p.read_bytes()),
    "whole_byte_inverse_exact": True, "all_other_top_level_functions_and_classes_AST_exact": True,
    "source_wiring": "Original recover_statuses after original recover_logins under already-open exclusive Journal, before Runtime/context binding/owner/task/pub",
    "unknown": "Original recovery provenance/custody/all-candidates checks unchanged; no adoption/cleanup of unknown files",
    "runtime": "UNRUN; actual production factory/restart retained permit causal control assigned Coreauthor",
    "scope": "SOURCE_ONLY_NO_RESTART_OR_DEFAULT_ACCEPTANCE",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
event = {
    "checkpoint": "root-recovery-wiring-v1/CHECKPOINT.json",
    "source_key": "sources", "sha_format": "string", "evidence": "root-denied-recovery-preservation-v1",
    "extra_stage_files": ["AGENTS.md", "docs/spec/mistakes-ledger.md"],
    "commit_message": "fix(brain): wire native status recovery and claim deny-only RPC companion",
    "summary_prefix": "- حُفظ تنفيذSTATUS عند الإقلاع",
    "now": (
        "ANSWER 2026-11-13 TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP auditedsourcefix/ABIclaim THISCOMMIT. "
        "Rootfactory originalrecover_statuses nowcalledafterrecover_logins underexclusiveJournal beforeanybinding/owner/tasks/publication, "
        "inverse58c1/allotherRootclasses-methodsASTexact; actualfactory/restart retainedpermitcontrol byCoreauthor UNRUN. "
        "ROOTCLAIM BEFORE METADATA SOURCE EDITS rpc2-denied-amendment-v1/CLAIM.json: newparallelclosed "
        "brain.status-current.denied.v2 exactformat/nonce/provider_id/start_nonce/check echo ONLY actualsameowned "
        "CANCELLING OR UNKNOWN originalSession/intent/exchange/currentSession+nonce+requestmatch. Denial grantsnothing/doesnotprovecleanup; "
        "request/positive20 reply/UIDs/header4/cap4096/Clock/EOF unchanged. PureData neverpermission. "
        "Onlynativeauthenticatedexactdenial throwsCurrentStatusDeniedError fromexistingwiremodule; genericEOF/malformed/timeout/localunknownHOLD unchanged. "
        "SafeBox catchesonlytypeddenial afterACTUALterminalEOFsession.close, SAMEownedcancelEvent+existingoutputstopCANCELLED, "
        "actualterminalEXITED unchanged/noReady/cleanupbit/fromDTO. BeforelaunchsamecancelEvent/existingtruthfulno-startCANCELLED refusal allowed. "
        "Coreauthor runtime/producer/query+new2; SafeBoxauthor wire/coreRPC/identityRPC/execution+new2 ONLY, Rootfactory+MFserialized. "
        "No status_protocol field/code/f6bprefix rewrite/newRootpayload/peer/permission. Newnegative ABI engineeringcompanion staysPhase6/c70. "
        "OtherknownSOURCE findings: CoreUTCbeforemap insertion/per-provider latestnotification, sendbroken/debt-only andV2clientprimarycleanup "
        "sameownerACTIVE; sourcefix2 7cc/39d6+oldsource69b preserved, testsallUNRUN/newCore2staticactive. "
        "ONEintegratednonauthorbatchACTIVE; RoottypedTimera6e/oldoracle1d29/SBoxf0da9ebe/Root62/MF32162f are retained "
        "snapshots, MFwillrepinafteractualSBoxdelta. Timerc990full4A7755PASS488e scopedonly. "
        "STARTUPUNHOOKED/VERSIONHELD/default/native/Homes/cohort/portal/release/full6OPEN. "
        "NEXT conditionalrelease typeddenycompanionafterthistrackedclaim, sealbothauthors/newcausalcontrols/repinMF, "
        "batchreview/pre-gate/realhealthy thenPortal8proposal4837. Latest54326syncLOCK_HELD/mirrorUNCONFIRMED/no break."
    ),
    "row": (
        "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; "
        "codex/p6-current-status-startup | THISCOMMIT Rootfactoryrecover_statuses WIRED SOURCE/inverse58c1/actualfactoryrestartcontrolUNRUN. "
        "CLAIM BEFORE SOURCE typedparallelRPC2denied exact5echo ONLYownedCANCELLING-orUNKNOWN/currentSession/intent; "
        "no permission/cleanupproof. Positive20/request/limits/RootABI/f6bprefix fixed. Core3+tests2/SBox4+tests2disjoint "
        "conditionalreleaseaftertrackedclaim; onlyauthenticateddenial afterrealcleanup maysetownedcancel/outputstop, actualterminalunchanged. "
        "GenericunknownHOLD unchanged. CoreUTC/notified/send/clientprimary sourcefixes+controlsACTIVE; allruntimeUNRUN/"
        "integratedbatchACTIVE/MF321needsrepinafterdelta. a6e/1d29/7cc/f0da sourcehistorypreserved/c9907755oldscopeGreen. "
        "exactPhase6c70+negativecompanion incompleteUNHOOKED/VERSION/default/native/cohort/portal/release/full6OPEN. "
        "NEXT typeddenycausalboth-debtcontrols/finalfreeze/MF/batchreview/pre-gate/healthy. |"
    ),
    "summary": (
        "- حُفظ تنفيذSTATUS عند الإقلاع، ووُصل التعافي الأصلي بمصنع التشغيل. "
        "أُسند إصلاح نتيجة الرفض الموثقة عند سحب الإذن، بحيث تُنهى الديون بعد التنظيف الحقيقي وتبقى الأخطاء غير المصنفة معلّقة. "
        "الاختبارات الفعلية والبوابة والراوتر والقبول الكامل للمرحلة٦ باقية؛ نجاح التوقيت٧٧٥٥ محفوظ."
    ),
}
cp = recovery / "CHECKPOINT.json"
cp.write_text(json.dumps({"sources": {name: sha(p.read_bytes())}}, indent=2) + "\n", encoding="utf-8", newline="\n")
event["checkpoint_sha256"] = sha(cp.read_bytes())
agents = W / "AGENTS.md"
t = agents.read_text(encoding="utf-8")
rules = (
    "- A recovery method is not a recovery path until the real production factory/startup invokes it under its original exclusive owner. "
    "Qualify retained genuine files through that factory/restart path; direct manual recovery calls alone do not prove startup wiring.\n"
    "- An authenticated explicit denial is separate from an unavailable or malformed transport. A deny-only disposition grants no work "
    "and proves no cleanup; only the original native terminal/EOF/owned cleanup may justify debt retirement. "
    "Never infer revocation from generic EOF or rewrite a native terminal to fabricate cancellation.\n"
)
assert rules.strip() not in t
agents.write_text(t.rstrip() + "\n\n" + rules, encoding="utf-8", newline="\n")
ledger = W / "docs/spec/mistakes-ledger.md"
t = ledger.read_text(encoding="utf-8")
title = "### 2026-11-13 Codex / Phase6: startup recovery wiring and explicit negative proof"
assert title not in t
ledger.write_text(t.rstrip() + "\n\n" + title + "\n\n"
    "Integrated SOURCE review found two actual missing links before runtime: recover_statuses had no production "
    "caller, and positive-only RPC2 could not classify a known owned revoked operation after real helper cleanup. "
    "Root wires original recovery after recover_logins under its existing Journal lock; unknown files still "
    "refuse. A separately claimed closed denied-v2 echo will cover only actual owned CANCELLING/UNKNOWN "
    "correlation, not arbitrary EOF or missing state. Denial is no cleanup acknowledgement; unchanged original "
    "terminal+EOF+HelperSession.close must finish before a typed negative output/owned cancel Event, with actual "
    "EXITED terminal retained. Positive fences/request/RootABI/codecs/limits remain fixed. Original source and "
    "88df proposal preserved; no runtime RED/cure/native/default claim. New real factory/restart, revoke and "
    "forward-then-raise/late-clean controls are required before qualification.\n", encoding="utf-8", newline="\n")
out = R / "_wf/codex-01a187fc/startup_denied_recovery_event_20261113.json"
assert not out.exists()
out.write_text(json.dumps(event, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"event": str(out), "claim_sha256": sha((E / "CLAIM.json").read_bytes()),
                  "brain_sha256": sha(p.read_bytes())}))
