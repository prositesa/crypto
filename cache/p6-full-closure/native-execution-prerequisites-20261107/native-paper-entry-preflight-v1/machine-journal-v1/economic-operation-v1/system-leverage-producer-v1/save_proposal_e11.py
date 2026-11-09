"""Read immutable Git source/AST only; never import the product or tests."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = Path(__file__).parent
PIN = "0f4bf8edc6a152f63126503cc9c3c6f4c97f7763"


def blob(path):
    return subprocess.run(
        ["git", "show", f"{PIN}:{path}"], cwd=ROOT, capture_output=True, check=True
    ).stdout


def save(name, data):
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (Q / name).write_bytes(encoded)
    return hashlib.sha256(encoded).hexdigest()


targets = {
    "src/trader/sys/service/paper_order_records.py": {
        "bind_engine", "enter_primary", "enter_system", "commit_async", "claim_sent_async",
        "never_sent", "_journal_request", "_journal_capture_current", "_snapshot",
    },
    "src/trader/execution/engine.py": {
        "__init__", "submit_system", "_submit_system", "_system_record", "_system_handoff",
        "resume_system", "_resume_system", "_submit",
    },
    "src/trader/execution/settings_writes.py": {
        "SettingsWriter", "SettingTarget", "SettingAudit", "prepare", "_write", "_read_back",
    },
    "src/trader/execution/system.py": {"AsyncSystemLedger", "SystemLedger"},
    "src/trader/adapters/paper/venue.py": {
        "_read", "_genesis", "_write", "_setting", "set_leverage", "_config", "_persist", "_context",
    },
    "src/trader/sys/service/paper_financial_source.py": {
        "bind_entry", "submit_economic", "_run_economic", "enroll_economic", "latest",
        "_task", "context", "_prepare_economic_commit",
    },
    "src/trader/sys/service/paper_plans.py": {
        "_Owners", "NativePaperPlans", "inputs", "_check_owners", "_check_risk", "_held",
    },
    "src/trader/risk/native_paper.py": {
        "NativePaperMachineSnapshot", "prepare_native_paper_journal", "commit_journal_async",
        "machine_snapshot",
    },
    "src/trader/sys/service/paper_runtime.py": {"_observe", "_publish"},
    "src/trader/store/repos/paper.py": {"_publish_native_journal"},
    "src/trader/store/repos/paper_risk.py": {
        "PaperRiskEvent", "origin_bindings", "_next_machine", "_next_dispatch_state",
    },
    "src/trader_domain/venue_core.py": {"select_native_leverage"},
    "src/trader_domain/exec_plan.py": {"_envelope"},
    "src/trader_domain/risk_evaluate.py": {"check_setting_change"},
    "src/trader/risk/engine.py": {"_retained_entry_root", "_prior", "_reread"},
    "src/trader/risk/paper_prepared.py": {"_prepare_native_paper_entry", "_EngineMetadata"},
}
files = {}
for path, wanted in targets.items():
    data = blob(path)
    text = data.decode("utf-8")
    lines = text.splitlines(keepends=True)
    nodes = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in wanted:
            content = "".join(lines[node.lineno - 1:node.end_lineno]).encode("utf-8")
            nodes.append({"name": node.name, "line": node.lineno, "end": node.end_lineno,
                          "source_sha256": hashlib.sha256(content).hexdigest(),
                          "ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()})
    files[path] = {"sha256": hashlib.sha256(data).hexdigest(), "nodes": nodes}

source = {
    "grade": "IMMUTABLE_SOURCE_AND_AST_ONLY",
    "source": PIN,
    "claim": "f59b890818643ecfe68bf1e24892c8f99bc5b6a8",
    "normal_sync_13781": "TERMINAL_LOCK_HELD; no override; cache mirror unconfirmed",
    "product_imports_or_execution": 0,
    "files": files,
}
source_hash = save("FROZEN_SOURCE_NODES_E11.json", source)

proposal = {
    "grade": "SOURCE_GAP_QUALIFIED_PROPOSAL_ONLY_NO_IMPLEMENTATION_LEASE",
    "owner": "/root/e11_takeover / win-naji; Root coordination/native; UID current economic source",
    "source": PIN,
    "source_evidence": {"path": "FROZEN_SOURCE_NODES_E11.json", "sha256": source_hash},
    "plans": {
        "P5_sha256": "d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2",
        "brain_sha256": "0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216",
        "P5_anchors": [
            "6 / N1,N2,N7: DispatchKey SETTING purposes; TX1/TX2/O2; no resend; CREATED without TX2 NOT_SENT, SENT UNKNOWN",
            "E12 lines1511-1531: original H5 first; flat and both order stores empty; min(target,family,bracket); symbolConfig read-back; audit each write; never write position/asset modes",
            "AM5 lines2121-2243: Core write_targets empty/no signed exchange/nonGET; PAPER model operation gives no LIVE/SafeBox authority",
        ],
        "bounded_scope": "Native funded USD-M PAPER SETTING_LEVERAGE before genuine entry. Existing isolated-mode requirement remains; other SYSTEM purposes/SETTING_MARGIN stay explicitly held.",
    },
    "actual_missing_chain": [
        {"id": "S1", "fact": "NativePaperOrderRecords.enter_system is an unconditional hard refusal. Actor is genuinely bound to Engine journal/orders/settlement/machine; this is a missing producer, not an invitation to impersonate PRIMARY."},
        {"id": "S2", "fact": "Actor already has claim_sent_async but not reserve_async/never_sent_async. Passing it as Engine.system today fails complete AsyncSystemLedger construction. Merely aliasing system=journal is insufficient."},
        {"id": "S3", "fact": "Original SettingsWriter.prepare needs actual Venue modes/config/quiet/read-back. Venue._read calls Source.latest through _genesis and takes its own lock. Source.latest currently permits only bootstrap Task or genuine issued PRIMARY economic operation. Distinct actual SETTINGS_PREP_READ DATA context is necessary BEFORE submit_system, with no send/approval grant."},
        {"id": "S4", "fact": "Original submit_system creates SETTING DispatchRecord with no order kind/client/side/quantity. Existing prepare_native_paper_journal and Store journal publisher require PRIMARY ORDER/CREATED OrderRecord; their calculator cannot be widened by a setting allow-list or fake order."},
        {"id": "S5", "fact": "Original _next_machine/_next_dispatch_state already represent nonPRIMARY dispatch without an OrderRecord and actual TX2/O2. Reuse these reducers; add a genuine setting issuer/calculation/physical publication boundary."},
        {"id": "S6", "fact": "UID current Source.submit_economic/enroll/_economic_known are explicitly PRIMARY/SENT/P4/SUBMIT_ORDER. SETTING requires a distinct issued operation and real parent P4/context lineage before original Venue._setting/_persist; no approval.target assignment or direct venue mutation."},
        {"id": "S7", "fact": "Native Venue._config already exposes selected_leverage=None after GR1; SettingsWriter does not mistake bookkeeping core.leverage1 for a genuine selected value. No _config or VenueCore.select_native_leverage change is needed."},
        {"id": "S8", "fact": "No current production caller composes SettingsWriter for native PAPER. Must run coordinator before Engine.submit/per-instrument lock. Nested submit_system inside that existing lock deadlocks; holding repository admission or Venue._read lock across the coordinator also reenters actual locks."},
    ],
    "minimal_caller_and_issuance": [
        "NativePaperSettings(runtime, records, plans) is a concrete original owner-bound service, not a callback factory. Original NativePaperPlans already retains actual runtime/financial/Source/Clock/intake/risk/risk-source/repository/venue/config/settings owner identities.",
        "prepare(intent, deadline_ns=...) first authenticates original latest intake result and exact retained committed P4 parent. A setting-only NativePlans helper calls original captured RiskEngine._prior/_reread through existing completed engine metadata; original binder/receipt/root/current-input checks remain. It returns actual fresh packet inputs/limits for original check_setting_change, not a caller DTO or new decision/approval. No long-lived prepare_paper_entry admission lease is carried through writes.",
        "Original H5 check uses fresh actual packet, selected PAPER synthetic bracket/profile/config/fee origins, original family and global caps. Parent approved target/envelope provenance stay exact. Changed parent/spec/bracket/config/limits/root/deadline refuses; no rebased entry grant. Finite defining originals for H5/envelope/SettingsWriter must be captured in their own defining modules before consumer import.",
        "An actual SETTINGS_PREP_READ context is bound to same coordinator Task/Runtime/Source/venue/Clock/config/current native machine and real read/reap custody. It enables only original Venue read methods; never SYSTEM send, PRIMARY, S9, ACTIVE or financial-root authority. The coordinator does not preacquire venue/admission/instrument locks.",
        "Original SettingsWriter.prepare runs unchanged. Its original set-leverage request/envelope/key routes through same genuine Engine.submit_system and a distinct actor SYSTEM_SETTING lease issued only for this exact stage/request. Origin retains actual parent MANUAL/AI provenance, not a rewritten SYSTEM origin.",
        "Actor reserve_async publishes exact original nonPRIMARY DispatchRecord TX1; claim_sent_async publishes actual TX2; never_sent_async uses original captured cleanup budget independently of expired send deadline. Same original Runtime retained reads/job, actual backend/Paper Writer/financial pair and physical accounting/install/reap are used. New typed system calculation has no OrderRecord and does not consume the entry H1 reservation.",
        "Source.submit_setting is a distinct issued SETTING_LEVERAGE variant, validates exact parent/context/stage plus actual SENT/task TX1 receipt. It transfers actual lock/work custody to the existing retained loop worker. Original set_leverage -> _setting -> select_native_leverage -> _persist remains the only economic action; same actual funding cut/UTC, Source contexts and financial intent set agree. No copied reducer, new pool/loop or age/clock restamp.",
        "Original SettingsWriter audit port is synchronous. A closed internal adapter may collect only the exact entries emitted by that original call, then coordinator must await actual owned audit FULL before exposing READY/entry. It cannot be a no-op, generic callback, on-loop Writer wait or unobserved queued-success claim. Audit records reference exact native TX1/TX2/O2/setting FULL/result; separate audit commit is not described as atomic with a past FULL.",
        "After original symbolConfig read-back exactly matches, original Engine.submit performs its normal intake/recheck/plan/currentness again. Setting publication does not rebase or donate a current entry approval. Same key cannot resend; changed target under same key is a conflict, not permission to overwrite.",
    ],
    "proposed_exact_source_lease": [
        {"path": "src/trader/sys/service/paper_settings.py", "nodes": "NEW whole concrete coordinator, SettingCheck/SettingAudit adapters, setting-stage/read loan, closed issuer/owner census. No user supplied callbacks or new numeric policy."},
        {"path": "src/trader/sys/service/paper_plans.py", "nodes": "Add setting-only current-input/parent preparation using existing authentic _Owners/_check_owners/_held and completed RiskEngine metadata originals. Existing inputs/build_planned PRIMARY behavior unchanged."},
        {"path": "src/trader/sys/service/paper_order_records.py", "nodes": "Explicit SYSTEM-setting versus PRIMARY/recovery task lease; enter_system; complete reserve/reserve_async, never_sent/never_sent_async, claim_sent_async branches; exact typed captures/finite issuer roles. Existing PRIMARY checks preserved."},
        {"path": "src/trader/risk/native_paper.py", "nodes": "New distinct system-setting capture/calculation/native work/result; authenticated noOrder machine publication; physical account/install witness. Extend existing work-kind dispatch only for this concrete variant; original PRIMARY journal and financial math unchanged."},
        {"path": "src/trader/store/repos/paper.py", "nodes": "New native system TX1/TX2/O2 and audit publication nodes over same actual Writer FULL/receipt; closed routing. Preserve economic/entry source guards, no CoreWriter waits in Paper FULL."},
        {"path": "src/trader/store/repos/paper_risk.py", "nodes": "Closed typed setting-origin/replay branch under existing plan_origin_json with distinct native-setting-origin.v1, actual parent P4/context/request/record/target checks; same journal event envelope if appropriate. Existing primary format/field/math/reducers unchanged; no DDL."},
        {"path": "src/trader/sys/service/paper_financial_source.py", "nodes": "Setting-preparation READ DATA scope, distinct issued setting operation/worker action/context/financial intent projection, actual setting FULL lineage and existing physical custody; PRIMARY economic branch remains strict."},
        {"path": "src/trader/adapters/paper/venue.py", "nodes": "Add native set_leverage entry routing to genuine source setting context/retained original task; finite defining roles. _setting/_config/_persist/core action bodies and old legacy paths unchanged."},
        {"path": "src/trader/sys/service/paper_runtime.py", "nodes": "New concrete SYSTEM setting work kind and result/physical-account restrictive routing in existing _observe/_publish; no new pool or loop. Existing cleanup/cancel/debt paths unchanged."},
        {"path": "src/trader_domain/exec_plan.py", "nodes": "EOF-only original _envelope function/Code/globals export; every old node unchanged."},
        {"path": "src/trader_domain/risk_evaluate.py", "nodes": "EOF-only original check_setting_change function/Code/globals export; every old node unchanged."},
        {"path": "src/trader/execution/settings_writes.py", "nodes": "EOF-only finite original SettingsWriter/constructor/prepare/helpers +SettingTarget/Outcome/check/audit field metadata export; every old algorithm/body unchanged."},
    ],
    "new_test_lease": [
        "tests/unit/service/test_native_paper_system_settings.py NEW whole genuine GR1/S9/ACTIVE/Intake/P4/H5/Venue selection/readback/audit controls",
        "tests/unit/service/test_native_paper_system_journal.py NEW whole actual actor TX1/TX2/O2/physical cancellation/restart/refusal controls",
    ],
    "do_not_edit": [
        "ExecEngine original loop/submit_system/handoff/locks/recovery, SettingsWriter algorithm, Domain H5/math/envelope projection bodies",
        "VenueCore selection/matching, settings defaults, leverage/capital numbers, Core write grants, SafeBox/LIVE, ordinary PRIMARY journal reducer",
        "Frozen price734/native test tree, Root price Root-clause investigation, UID moving economic source before serialized handover",
    ],
    "meaningful_controls": [
        "Original-source baseline: genuine actual Engine/actor selected=None refuses submit_system before write; passing actor as system currently fails complete AsyncSystemLedger constructor. Distinguish these real boundaries; no fake engine/ledger/order.",
        "First genuine GR1->S9->ACTIVE +original RiskCollector/Intake/P4 -> H5 -> SYSTEM TX1/TX2 -> original leverage action -> samePaperFULL/financial-risk accounting/install -> original readback/audit; None becomes actual program-selected value, not force1. No principal/funding/wallet/pool/fee change from choosing a setting, no order/fill/ACK fabrication.",
        "Actual setting target/caps/brackets/parent receipt/intake/version/Clock/Task/Runtime/Source/Writer/machine/request/boot/horizon provenance; wrong/copied/stale/closed inputs and changed original methods/code/property before first import or after binding refuse donor0 then restored genuine flow.",
        "H5 refusal, either working store nonempty, open position, missing data, mismatched read-back, wrong mode, margin unsupported; no effect or no further entry, exact original code/data retained.",
        "Actual CREATED noTX2 O2, actual SENT no resend, duplicates/changed target same key, genuine restart recovery no PRIMARY alias; do not invent terminal OUTCOME/ACK from successful setting readback.",
        "Real Writer-hold/Core-response and real SystemClock/currentness controls; original registered functional wait only in test fixture, product windows/4s price age/500ms/report budgets unchanged.",
        "Observer cancel/process interrupt before/after real FULL, actual late receipt/account/install/reap, cleanup failure debt; no rollback or success inferred from missing observation. Audit failure cannot expose READY or entry.",
    ],
    "reuse_and_remaining": {
        "reuse_only_after_input_qualification": "Original SYSTEM157 recovery/1332, primary JOURNAL/MODEL/READ/retained actor receipts, price source review, native GR1/S9/ACTIVE component proofs remain bounded; current economic0f4 prep statics are not native acceptance.",
        "genuine_positive_dependency": "Root current genuine Source/price/shared setup remains actual native RED at strict Funding._point final Root comparison. The earlier 17s-age expiry inference is withdrawn. No new sampling/age remedy is proposed here.",
        "future_default_caller": "Actual native machine/execution coordinator must invoke settings.prepare before Engine.submit; no current default caller exists. This producer alone does not close default composition/whole phase. Do not add circular Engine->settings nesting.",
        "recovery_terminal": "Original system SENT remains UNKNOWN/no resend unless real authenticated operation result is consumed by a future specified terminal machine; setting readback alone is not synthetic ACK.",
        "gates": "Exact source/current default pregate +printed affected owner scope, selector AST/reserved names, one independent integrated source review, original native causal then genuine positive/refusals, affected architecture/H1-H5, union/full gates, verified merge/deploy/acceptance remain required.",
        "coordination": "Root must serialize exact overlapping 6 economic producer files with UID at immutable checkpoint/ordinary dependency merge. E11 has no product lease and has edited no product/tests in this preflight.",
    },
    "native_or_product_execution": 0,
    "next": "Root chooses/releases exact node lease after reading this bounded producer contract; then E11 claims isolated same-goal branch before source, preserving UID/price histories. No user decision or new leverage/capital number is needed.",
}
proposal_hash = save("SYSTEM_LEVERAGE_PRODUCER_PROPOSAL_E11.json", proposal)
print(json.dumps({"source": PIN, "source_evidence_sha256": source_hash,
                  "proposal_sha256": proposal_hash, "native": 0}, indent=2))
