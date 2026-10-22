"""Source-only design writer: no product import, scanner execution or test collection."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT = HERE / "actual-b8-owner-integration-contract-linux-01a16039-v1.json"
assert not OUT.exists()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


sources = [
    "docs/spec/RULES-PRECEDENCE.md", "docs/spec/master-prompt.md", "docs/spec/readme-answers.md",
    "docs/spec/decision-quality-requirements-2026-10-19.md", "docs/ARCHITECTURE.md",
    ".cache/brain-design/PLAN.md", ".cache/ROADMAP.md", ".cache/linux-design/PLAN.md", ".cache/p5-design/PLAN.md",
    "pyproject.toml", "src/trader/agent/__init__.py", "src/trader/admin/ctl/entry.py",
    "src/trader_harness/supervisor/__init__.py", "src/trader_harness/providers/__init__.py",
    "src/trader_domain/brain_context.py", "src/trader_domain/brain_grounding.py",
    "src/trader_domain/brain_pack.py", "src/trader_domain/brain_outputs.py", "src/trader_domain/brain_wire.py",
    "src/trader_domain/brain_records.py", "src/trader_domain/brain_catalog.py", "src/trader_domain/clock.py",
    "tests/architecture/test_tripwires.py", "tests/architecture/rules/scope.py",
    "tests/architecture/rules/contracts.py", "tests/architecture/rules/imports.py",
    "tests/architecture/test_import_contracts.py", "tests/unit/boundary/test_scope_rule.py",
    ".cache/brain-design/quality-uplift-20261022/canonical-frame-exchange-independent-design-review-worker-01a16039-v1.json",
    ".cache/brain-design/quality-uplift-20261022/canonical-frame-testproof-v1/source/tests/unit/brain/framed_exchange_fixture.py",
    ".cache/brain-design/quality-uplift-20261022/canonical-frame-testproof-v1/source/tests/unit/brain/test_framed_exchange_boundary.py",
    ".cache/brain-design/quality-uplift-20261022/role-cards-bp2-quality-candidate.json",
    ".cache/brain-design/quality-uplift-20261022/portfolio-role-card-bp2-addendum-root-20261022.json",
    ".cache/brain-design/quality-uplift-20261022/paired-prompt-evaluation-contract.json",
    ".cache/ai-tools/provider-subscription-audit-20261021/provider-dispatch-v2/source/src/trader_harness/providers/dispatch.py",
]
pins = {relative: {"sha256": digest(ROOT / relative), "bytes": (ROOT / relative).stat().st_size}
        for relative in sources}
anchor_names = {
    "src/trader_domain/brain_context.py": {"GroundedContextView", "PreparedGroundedContext", "prepare_grounded_context", "_prepare_closed"},
    "src/trader_domain/brain_grounding.py": {"validate_transport_output", "GroundingContractError"},
    "src/trader_domain/brain_wire.py": {"BrainCallRequest", "BrainCallResult", "CallCancel", "LinkFrame", "encode_frame", "decode_frame"},
    "src/trader_domain/brain_pack.py": {"EvidencePack", "pack_bytes", "pack_sha256", "MarketFacts"},
    "src/trader_domain/brain_outputs.py": {"_checked_call", "parse_output", "Parsed", "Abstain"},
    "src/trader_domain/brain_records.py": {"AiCallRecord", "RecordKind", "CycleSkippedRecord", "SecurityEventRecord", "JournalEntry", "verify_chain"},
    "src/trader_domain/clock.py": {"Clock", "SystemClock", "ManualClock"},
    "tests/architecture/test_tripwires.py": {"_may_hold_code", "test_packages_that_a_later_phase_owns_are_empty", "test_package_docstrings_name_the_owner_phase_that_the_scope_table_uses"},
    "tests/architecture/rules/scope.py": {"package_content_findings"},
    "src/trader/admin/ctl/entry.py": {"main", "_main_market", "production_market_wiring"},
    ".cache/brain-design/quality-uplift-20261022/canonical-frame-testproof-v1/source/tests/unit/brain/framed_exchange_fixture.py": {"_exchange_closed", "exchange_prepared_frame_once"},
    ".cache/ai-tools/provider-subscription-audit-20261021/provider-dispatch-v2/source/src/trader_harness/providers/dispatch.py": {"dispatch_role_once", "role_chain"},
}
anchors = {}
for relative, wanted in anchor_names.items():
    tree = ast.parse((ROOT / relative).read_bytes(), filename=relative)
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in wanted:
            found[node.name] = {"line": node.lineno, "end_line": node.end_lineno,
                "ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}
    assert set(found) == wanted, (relative, wanted - set(found))
    anchors[relative] = found

basis_paths = [
    "canonical-grounding-context-v1/actual-new5/actual139-root-completed-audit.json",
    "canonical-grounding-context-v1/actual-new5/actual139-independent-completed-peer-r11-v2.json",
    "canonical-frame-testproof-v1/fresh52-four-completed-root-audit.json",
    "canonical-frame-testproof-v1/fresh-four-runtime-independent-peer-r11-v1.json",
    "canonical-frame-testproof-v1/causal7-completed-root-audit-v1.json",
    "canonical-frame-testproof-v1/causal-seven-completed-independent-peer-r11-v1.json",
]
basis = {relative: {"sha256": digest(HERE / relative), "status": json.loads((HERE / relative).read_bytes())["status"]}
         for relative in basis_paths}
dispatch_review = ROOT / ".cache/ai-tools/provider-subscription-audit-20261021/provider-dispatch-v2/root-review-01a16039.json"
basis[dispatch_review.relative_to(ROOT).as_posix()] = {"sha256": digest(dispatch_review),
    "limit": "Accepted fake-only dispatch87, not a production dependency, readiness owner or account qualification"}
absent = ["src/trader/agent/brain", "src/trader/sys/service", "src/trader_harness/supervisor/runner.py",
          "src/trader_harness/supervisor/link.py", "src/trader_harness/supervisor/spawn.py"]
assert all(not (ROOT / relative).exists() for relative in absent)
core_calls = []
names = {"prepare_grounded_context", "dispatch_role_once", "parse_output", "AiCallRecord", "OutputCheck", "BrainCycleEngine"}
for path in sorted((ROOT / "src/trader").rglob("*.py")):
    for node in ast.walk(ast.parse(path.read_bytes(), filename=path.relative_to(ROOT).as_posix())):
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
            if name in names:
                core_calls.append({"path": path.relative_to(ROOT).as_posix(), "line": node.lineno, "callee": name})
assert core_calls == []
new_paths = ["src/trader/agent/brain/__init__.py", "src/trader/agent/brain/prompts.py",
    "src/trader/agent/brain/check.py", "tests/unit/brain/test_prompt_binding.py",
    "tests/unit/brain/test_output_check_owner.py"]
assert all(not (ROOT / relative).exists() for relative in new_paths)

proposal = {
    "status": "READ_ONLY_MINIMAL_B7_B8_APPLICATION_OWNER_CONTRACT_NO_IMPLEMENTATION_OR_ACTUAL_OPENING_GRANT",
    "same_task": "Existing quality-uplift/B7/B8 SAME root claim; no new phase/lane/project/memory",
    "conclusion": "CFE-S01 is a real missing application-owner and package-policy dependency. Resolve it through the planned exact trader.agent.brain opening plus AR-B-10, and a small core owner using canonical L0 context/wire. A third test-only exchange API, L0 callback or admin-ctl hookup does not close it. This contract is the concrete path, not a declaration that the blocker has already passed.",
    "actual_source_inventory": {"absent_paths": absent,
        "actual_core_calls_to_context_dispatch_parser_records_or_B8_owners": core_calls,
        "existing_entry": "src/trader/admin/ctl/entry.py::main builds diagnostic market/Vault wiring only. It is not a brain service entry and must remain unchanged by this scope.",
        "future_real_entry": "src/trader/sys/service/app.py and server.py are the original L8 composition/listener owners, currently absent. B7/B8 must attach there after their prerequisites; a cache fake owner is not an active application pipeline."},
    "accepted_basis_no_reexecution": basis,
    "basis_limits": {"frame52": "Private trusted fake-byte-port52x4 only; no actual owner. Reuse closed source/evidence, no rerun.",
        "causal7": "Six first functional oracles plus CF07 redundant-cap survivor; preserve survivor/zero later-assertion credit. Do not weaken either existing cap to obtain a kill.",
        "canonical139": "Actual canonical context/grounding and tests are shared unchanged; supplied-context validation is not time/provider/financial provenance.",
        "dispatch87": "Reuse existing catalog IDs, role-chain/first-seat/exactbool/supplied chronology semantics as design. Do not import the HARN fixture into core or create a second registry."},
    "minimum_future_source_scope": {
        "NEW5": [{"path": p, "preimage": None, "exists_now": False} for p in new_paths],
        "responsibilities": {
            "__init__.py": "Docstring-only early-brain B7/B8 owner; parent trader.agent stays original docstring-only, never falsely Phase1.",
            "prompts.py": "Deterministic core request-plan factory: detached original EvidencePack, selected immutable existing role-card/version inputs and already-approved charter/project context; render exact text from that same captured full pack, build original BrainCallRequest, then canonical prepare_grounded_context before any external port. No duplicated prompt cards, L0 callback, model or network.",
            "check.py": "Existing planned OutputCheck becomes the one-attempt core boundary owner. It owns pending identity, exact framed handoff, timeout/cancel/result validation and journal correlation over trusted injected B7/L8 ports. It imports canonical L0 only; no harness/admin/config/marketdata/store/sys import, including TYPE_CHECKING.",
            "tests": "New prompt-binding and owner lifecycle suites over genuine canonical frames/context plus controlled fake link/journal/ManualClock scheduler. Existing139/52/87 suites are not automatically repeated."},
        "API_choice": "prompts.prepare_call_plan(...) -> private PreparedCallPlan; OutputCheck.exchange_once(plan, *, link, deadline, journal) -> private CheckedCallFacts. Ports and private holder types live in these core modules, not pure L0. The plan captures one selected provider/account/model/schema/symbol and the same original context; no API to recapture caller DTOs after a port call.",
        "API_limit": "These are proposed engineering names/signatures within already-planned prompts.py/check.py, not implemented APIs or a new wire/schema. A new component under actual src would still have no running callsite until original L8/B7 composition exists."},
    "exact_architecture_opening_required_before_actual_adoption": {
        "existing_paths": ["tests/architecture/rules/scope.py", "tests/architecture/test_tripwires.py",
            "tests/architecture/rules/contracts.py", "pyproject.toml", "docs/ARCHITECTURE.md"],
        "package_table": "Add exactly EARLY_BRAIN_PACKAGES={trader.agent.brain}; union that exact child into CODE_PACKAGES. EARLY_BRAIN_GRANTS is empty for this boundary slice. No socket/process/credential/stream/trade/URL row, no broad trader.agent or supervisor/provider opening.",
        "parent_rule": "Original package_content_findings checks direct *.py and documents that subpackages are checked independently. Parent agent can therefore remain empty while the explicitly allowed child exists. Keep scanner function bodies exact, with positive/negative package/documentation tests.",
        "AR_B_10": "Install original plan AR-B-10-AGENT as a forbidden indirect-import contract from trader.agent to the existing core adapters/admin/config/execution/marketdata/risk/store/sys/tools/learn plus trader_harness, cryptography, socket, ssl, httpx2, websockets, subprocess, multiprocessing, pty. Use actual existing module names as original plan requires; add a real violating and allowed fixture. Keep existing AR-R-01, AR-R-01-IND, AR-D-01 and AR-SB contracts intact.",
        "deferred_inventory": "Narrow only the existing INV-03 import-path deferred row for agent once AR-B-10 actually enforces it; tools/learn remain deferred. Add matching typed contract source/test inventories rather than deleting a debt row wholesale.",
        "CFE_S01_current_status": "NONCLEAR_ACTUAL until these exact declared changes and their actual gate pass. No suppression, missing initializer, fake Phase1 label, dynamic import or L0 relocation."},
    "formal_plan_changes_and_phase_order": {
        "files": [".cache/brain-design/PLAN.md", ".cache/ROADMAP.md", "docs/ARCHITECTURE.md"],
        "required_content": [
            "Describe this bounded B7/B8 call-boundary foundation and exact source/policy paths inside the existing rows47/48; clarify it is not the whole cycle/runner/journal/service.",
            "Define exact prompt binding below and correlate local no-result attempts honestly; no undefined prompt_sha256 or synthetic provider ABSTAIN.",
            "Keep the original dependency chain P4-V -> L6/L7/L8 -> LX-V -> B6 -> B7 -> B8 activation. Pure cache/source preparation is useful now; it does not satisfy these predicates.",
            "If root elects to advance actual package-foundation adoption before original portV, state that schedule change explicitly, reconcile M84/M85 and current work claims, and review its exact boundary/test scope. Do not treat generic parallel instruction or this report as a hidden phase-gate waiver."],
        "engineering_choices_already_in_authorized_build": "Canonical child placement, core ownership of ports, deterministic hashing, precise boundary contracts/tests, explicit source/task decomposition and honest failure representation do not require a new user product decision. Root can review/claim their concrete cache implementation and maintain the engineering plan within existing authority.",
        "user_decisions_not_changed": "No new money/hard limit/learning cutoff/routing-quality threshold, paid access, account rotation, vendor tool use, vault grant or LIVE confirmation. Existing M77/user ceilings/source sufficiency remain binding. No routine permission question is needed to complete this design or a later root-granted cache prototype."},
    "prompt_and_pack_binding": {
        "single_capture": "Capture/revalidate a private original pack with strict native existing types/warnings=error before renderer or any link/journal callback; render and create the canonical prepared context from that same detached pack. Compare context inspection full-pack and per-text hashes against the factory's rendered facts before any begin/handoff. No caller pack/request reread after capture.",
        "whole_pack": "Use original brain_pack.pack_bytes (includes SelfReview and section membership) as the exact evidence value embedded by the deterministic renderer. Request.pack_sha256 and pack_ref keep original market-content semantics, which intentionally exclude SelfReview. Never substitute market SHA as proof of full prompt content.",
        "text_format_choice": "User text is a canonical JSON data envelope with one evidence_pack value equal to strict-decoded pack_bytes and separately named code-validated project/peer/lesson data when that owner exists. Canonical re-encoding of the evidence_pack value must reproduce exact pack_bytes. Existing role card/schema instructions stay in system_text. This selects an implementation format, not new card prose/output fields; unavailable optional context stays explicit rather than fabricated.",
        "existing_cards": "Reuse role-cards-bp2-quality-candidate and portfolio addendum by reviewed version/hash. They remain candidates pending evaluation/adoption; do not claim their prose creates calibrated STRONG capability or honest reasoning.",
        "hashes": {"market_pack_sha256": "Existing EvidencePack.content_sha256 / BrainCallRequest.pack_sha256.",
            "full_pack_canonical_sha256": "SHA256(pack_bytes(detached_full_pack)).",
            "text_utf8_hashes": "SHA256(exact system_text.encode(utf8)) and exact user_text.encode(utf8), no newline normalization.",
            "proposed_prompt_sha256_formula": "SHA256(canonical_bytes({system_text: exact_system_text, user_text: exact_user_text})); define prospectively as core-text-pair-v1 in the engineering plan/journal binding, never reinterpret historical hashes.",
            "frame_hashes": "SHA256 of exact original length-header-plus-canonical CALL_REQUEST bytes passed once and exact native complete returned frame. Distinct from prompt/text/pack hashes."},
        "attestd_limit": "Latest SI/brain amendment places privileged charter first through attestd. Core B1/text/frame hashes prove only core bytes offered to BrainLink, not final provider-visible bytes if attestd materializes/prepends content. Real activation needs the B6/B10/SI attested effective-input binding and charter/project/version/hash correlation; do not assert core frame equality to CLI/model receipt."},
    "owned_sequence": [
        "Receive one owner-selected native PreparedCallPlan, not free-form provider callback selection. Admission/readiness/account/model/terms/budget and prompt-secret guards must come from original B6/B7 owners; absent owners cause zero real calls. READY or STRONG is never inferred here.",
        "Use the same plan context to obtain one fresh outbound request and inspection, encode original CALL_REQUEST before any external call, and hash that same immutable bytes object including the header. Register a single pending request_id bound to selected provider peer/account/model/cycle/role/attempt/full-pack/text/frame facts before handoff.",
        "Durable journal begin must succeed before a frame handoff attempt. Mark HANDOFF_ATTEMPTED before invoking the trusted link, because an exception can occur after a write. At most one handoff; no automatic retry/reselection/repair. A successful local send return is not model receipt.",
        "Use the injected original Clock/L8 deadline scheduler. Reuse C9 role/local timeout and two-second margin; choose no new numeric defaults. Record local monotonic admission/send/receive facts without treating them as exchange UTC. The already tested numeric started/received/deadline order is consistency only until B6/B7 original clock ownership is established.",
        "On original deadline expiry, cancel one pending request using unchanged CallCancel(request_id), at most once if handoff was attempted. Do not resend CALL_REQUEST. Caller shutdown/process-control cancellation preserves its identity after owned cleanup. A cancel write failure never masks active cancellation, and a late/duplicate response cannot reopen the terminal request.",
        "Require exact native bounded complete response bytes, then original strict decode_frame accepting CALL_RESULT only. Check selected peer/pending request identity and original result provider/account/model/schema context, including original chronology and core admission/deadline bounds. Validate through the same PreparedGroundedContext; no second B2 parser or caller recapture.",
        "Keep transport ABSTAIN distinct from OK+parserAbstain and OK+Parsed. Preserve NO_TRADE as a valid parsed decision, not a transport fault. Never upgrade B1 OK or schema-valid JSON to source sufficiency, financial approval, quorum, calibrated probability or execution authority.",
        "Append a real AiCallRecord only for a genuine validated BrainCallResult: transportABSTAIN -> NOT_CHECKED; OK+Parsed -> PARSED; OK+parserAbstain -> ABSTAIN with existing reason/message. Join by exact request/cycle/role/attempt and selected provider/account/model plus captured prompt/pack binding. No record is built from mutable caller data after a callback.",
        "No validated result reaches pool/prediction/discussion consumption until terminal correlation append succeeds. Journal failure gives local refusal; it does not rewrite the provider's result. Clear owned bound methods/plan/callback/frame/result/exception references before fresh fixed ordinary error; preserve active BaseException identity through cleanup. Fixed repr does not make answer/repair/project data public-log-safe."],
    "journal_gap_and_concrete_B7_followup": {
        "current_gap": "AiCallRecord requires a BrainCallResult; invalid/missing B1 response has none. CYCLE_SKIPPED is before-any-call only, SecurityEvent has a finite security taxonomy, so neither is a generic replacement. Forging transportABSTAIN would lose provenance.",
        "recommended_append_only_design": "B7 adds one explicit CALL_ATTEMPT record family with BEGIN and LOCAL_REFUSAL events, closed local stage/reason and the same captured request identity plus core-text-pair-v1/full-pack/market/text/frame hashes. BEGIN precedes handoff; LOCAL_REFUSAL records no invented result. A real AiCallRecord closes a valid-result attempt; BEGIN left by crash means unresolved/maybe-sent, never never-sent.",
        "versioning_and_paths": "Separate source/schema scope for src/trader_domain/brain_records.py + original record tests/goldens, then planned src/trader/agent/brain/journal.py and B7 sink adapter. Choose append/version compatibility explicitly and retain historical v1/hash-chain readers; do not edit frozen records/wire in the initial NEW5 owner slice.",
        "initial_owner_proof": "Trusted injected fake sink can prove begin-before-handoff/correlation/failure closure without inventing a durable format. Actual use remains blocked until real B7 journal/durability/replay/versioning exists; this is not a journal-completion claim."},
    "activation_dependencies_not_conferred": [
        "P4-V and original Linux portV/L8 native service/server lifecycle; no diagnostic ctl shortcut.",
        "B6 runner, immutable original provider tools, peer checks, canary/model selection, original account/terms/readiness/budgets/secret guards, cancellation and process-group cleanup. DeepSeek installed/ready remains false/unknown after v6 failure; no account status is claimed for any of the eight IDs.",
        "B7 authenticated BrainLink/pending ownership, journal writer/replay/settings/provider book and original time-owner contract.",
        "B8 MarketFacts adapter/closed-bar/source provenance, PackBuilder, deterministic project/self-review builder and actual live callsite.",
        "Latest attestd/SF and BR-AUTH registration for effective prompts and FINAL authority; no early claim from the current DecisionV1 parser.",
        "B9 role discussion/RISK/FINAL/diversity, B3/LE calibration/original label availability and economic evaluation. No automatic learning/risk threshold is added."],
    "meaningful_new_verification_scope_not_executed": [
        "Whole-AST/raw conservation of canonical139/dispatch fixture dependencies; new production imports remain core->L0 only. Exact-child positive, parent/unrelated future-package negative, real AR-B-10 violating fixtures including TYPE_CHECKING and indirect harness/core paths; original CLK/HYG/scope/suppression checks and actual import-linter contracts.",
        "Genuine original B1 roundtrip from deterministic full-pack renderer. Observe the identical immutable byte object handed once, header-inclusive hashes and exact selected context. Caller mutation after plan creation must not redirect pack/request/account/text.",
        "SelfReview-only change leaves market SHA fixed but changes full-pack/evidence/text/frame hashes; exact rendered JSON evidence value roundtrips to pack_bytes. Missing/mismatched full-pack binding refuses before begin/link. Existing card contents/version pins unchanged.",
        "ManualClock/deadline fake: expiry before dispatch -> zero calls; expiry after attempted handoff -> one original CallCancel/no second request; cancellation, no-response, duplicate and late results remain closed. Different cleanup BaseException cannot mask the original active control object.",
        "Journal BEGIN failure -> zero handoff; malformed/noresponse -> local attempt refusal, no fabricated AI_CALL; real result maps transport/Parsed/parserAbstain correctly; terminal append failure -> no pool/prediction release. Crash/pending replay remains explicit future B7 evidence.",
        "Response native type/cap/wrong verb/noncanonical/duplicate/model identity and B2 range/source-reference refusal use original codecs/parser; no donated port error code, parser replacement, provider ABSTAIN or NO_TRADE fabrication.",
        "Owned traceback lifetime/privacy and reusable context after refusal, without promising caller/foreign-frame or same-process introspection isolation. Ports never invoked by L0 and no callback occurs under a core publication/CAS lock.",
        "After separate candidate source/static dual review and runtime release, run only new affected modules with fake ports/sink/Clock on isolated Linux legs plus exact architecture checks; old52/139/87 evidence is not rerun by habit or relabeled. Finite causal controls target first observable owner properties; retain equivalence/survivors."],
    "source_preimage_pins": pins,
    "fresh_AST_anchors": anchors,
    "limits": {"implementation_grant": False, "actual_phase_or_package_opened": False,
        "product_imports_collection_tests_or_runtime": 0,
        "accounts_provider_model_router_network_calls": 0,
        "actual_source_docs_HF_SAME2_memory_git_sync_changes": False,
        "financial_authority_current_UTC_or_measured_quality_gain": False},
    "writer": {"path": Path(__file__).name, "sha256": digest(Path(__file__))},
}
assert all(digest(ROOT / relative) == item["sha256"] for relative, item in pins.items())
OUT.write_bytes((json.dumps(proposal, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))
print(json.dumps({"path": OUT.name, "sha256": digest(OUT), "source_pins": len(pins),
    "AST_anchor_files": len(anchors), "basis_receipts": len(basis), "status": proposal["status"]}))
