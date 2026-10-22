"""Read-only top-down contract scope using the existing registry/wire/routing."""
from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
paths = [
    "src/trader_domain/brain_catalog.py", "src/trader_domain/brain_ensemble.py",
    "src/trader_domain/brain_wire.py", "src/trader_domain/brain_specs.py",
    "src/trader_domain/brain_cli.py", "src/trader_domain/brain_outputs.py",
    "src/trader_harness/providers/__init__.py", "src/trader/config/keys.py",
    ".cache/brain-design/PLAN.md", ".cache/si-design/PLAN.md", "docs/AI_PROVIDERS.md",
    "docs/spec/readme-answers.md", "tests/unit/brain/test_ensemble.py",
]
pins = {p: {"sha256": sha(project / p), "bytes": (project / p).stat().st_size} for p in paths}
proposal = {
    "status": "READ_ONLY_TOP_DOWN_FAKE_ONLY_COMMON_DISPATCH_SCOPE_FOR_ROOT_REVIEW",
    "recommendation": "Approve the narrow cache-only common transport binding contract below, using existing ProviderId/RoleRouting/SeatState/BrainCallRequest/BrainCallResult/ProviderStatusReport. Do not build a second registry, ProviderBook, readiness policy, real runner, credentials or model adapters. Existing B7 ProviderBook has no implementation, so a new 'installed+login =>READY' rule would be a policy bug; keep readiness supplied explicitly by the future owner and synthetic testfixtures only.",
    "why_scope_first": "Actual source provides normalized L0 wire/routing, but production provider packages are docstring placeholders and B7 ProviderBook/lifecycle/budget source is absent. End-to-end READY derivation/automaticfallback would require currently missing ownerpolicy. This proposal is bounded to one application transport attempt and explicit observation separation. Root can approve defaults without asking user or pretending production providers are READY.",
    "reuse_exact": {
        "registry": "brain_catalog.ProviderId/FAMILY_OF/PLANS_OF/LOCAL_ROLES remain sole identity/role-family/plan vocabulary. All Claude/AGY/Codex/Grok/Copilot/Kimi/DSH/Ollama IDs already exist. No parallel provider enum, manifest scan, persistent catalog or changed configuration defaults.",
        "routing": "brain_ensemble.RoleRouting.chain and SeatState used directly. Preserve current chain order, at-most2hops, localrole restrictions, CopilotFree/unknownneverFINAL, familydiversity and every existing explicit routingsetting. No manually rebuilt provider-priority list.",
        "wire": "brain_wire.ProviderStatusReport,BrainCallRequest,BrainCallResult with existing Pydantic strict validation and reason enums. No AIRequest/AIResponse duplicate DTOs. B1 wire model_consistency/hash rules remain unchanged; revalidate offered DTO data so model_construct/frozen-object mutations do not bypass them.",
        "boundaries": "ProviderSpec/SPECS only exist for Claude/AGY now; this contract must NOT fabricate real launchspec rows or call spec_of for unsupportedproviders. Fakebindings are per-test in-memory transports keyed by existing IDs, not installed adapters or credentialmodels. The legacy docs AIProviderPlugin stays documented; this cache contract is the normalized core-runner seam under existing B1/B6/B7/B13-B15, not a competing catalog.",
    },
    "smallest_contract": {
        "cache_location": ".cache/ai-tools/provider-subscription-audit-20261021/provider-dispatch-v1/ (only after parent scope review)",
        "candidate": "provider_dispatch.py plus focused test_provider_dispatch.py and a pinned minimal read-only closure snapshot of required actual trader_domain modules. Never import current mutable projectruntime or mount rootrepo/accounts into tests; do not rerun existing brain suites.",
        "transport_protocol": "ProviderAdapter Protocol: status()->ProviderStatusReport; call(request:BrainCallRequest)->BrainCallResult. Bound ProviderId is supplied by the existing per-cycle binding map. No login/install/listmodels/cancel/childprocess functions in this firstcontract.",
        "observation": "observe(provider:ProviderId,adapter:ProviderAdapter)->ProviderStatusReport: revalidate strict report and require report.provider_id equals bound ID. Return observation only. It NEVER constructs SeatState(True), changes ProviderBook, enables a provider, or converts installed/version_ok/signed_in/sourcecapability into READY.",
        "selection": "role_chain(role:Role,routing:RoleRouting,states:Mapping[ProviderId,SeatState])->tuple[ProviderId,...] delegates existing chain without policychanges. Caller readiness originates from future ProviderBook; cache unitfixtures are clearly synthetic and current-status demo uses allreadyFalse. API-key providers remain excluded by existing routing.",
        "attempt": "dispatch_role_once(role,routing,states,bindings:Mapping[ProviderId,ProviderAdapter],requests:Mapping[ProviderId,BrainCallRequest],*,now_utc_ns:int)->BrainCallResult|None. Compute chain via existing routing and use only its firstseat. Emptychain=>None, no invented providerresult. Missing firstbinding/request is a closed contractrefusal with0calls, not a silent skip/automaticfallback. No secondhop/retry/repair/budget execution in this slice.",
        "before_call": "Require the request's role matches selectedrole and exact strictmodel. Its account/model/requestid/systemtext/packhash remain caller-supplied through existing B1 model, never built from a token/accountfile or default shared across providers. Require explicit native now_utc_ns using existing UtcNs domain and now<request.deadline before invoking fake transport; no hostclock or invented timeout.",
        "after_call": "Revalidate strict BrainCallResult then require result.provider_id selectedID, request_id/account_id/model match corresponding request, received_utc_ns<=request.deadline and lockdown_ok consistency per B1 model. Identity/deadline/protocol errors raise a new cache-private fixed ProviderContractError(code), no vendoroutput/secret/context echo, and never rewrite anotherprovider's result. ABSTAIN remains ABSTAIN with existing closedBrainReason. Unknown/failing fake transport is a contractrefusal, not fabricated ready/OK status.",
        "explicit_end": "Result here is normalized TRANSPORT output only; output_json is not a validated tradingdecision. Existing brain_outputs.parse_output(request schema,request,EvidencePack) is the next B2 boundary and requires real callerpack/symbol context. This slice must label that boundary rather than invent an evidence pack or parse('{}') as a validdecision. No pool/discussion/quorum/entry/execution authority from successful fake call.",
    },
    "fake_test_matrix": [
        "Use all8 existing providerIDs Claude/AGY/Codex/Grok/Copilot/Kimi/DSH/Ollama through the same in-memory FakeAdapter protocol, syntheticstatus/request/result fixtures only. No spec/CLI/account/model/network calls. DSH hypothetical transport test is not actualfree entitlement or installedroute; saved realstatus remains failed/unavailable.",
        "Observe technical installed/version metadata (including signed_inUnknown) while supplied SeatState.ready=False and prove dispatch calls0; even hypothetical allcapabilitiesTrue cannot change suppliedBook readiness. Current demo states allfalse; DSH installedfalse reflects savedv6 failure. Never attach READY to mechanismcapability alone.",
        "Explicit syntheticready cases exercise inherited RoleRouting/default/customchains, localonlyFORECASTER/SCREENER, CopilotFree/unknownneverFINAL, familydiversity and preexisting maxhops. Requests are built per selectedprovider/account/model; no extra registry, providerorder or free/premium policydefaults added.",
        "Missing firstadapter/request, wrongrole, expireddeadline and noeligibleprovider give0calls. One eligible provider gives exactly1call. ABSTAIN from firstprovider does not trigger automaticretry/hop; future B7-B9 budget/repair owns that. Assert pendingproviders' real SPECS still unchanged and cannot become runnable simply from bindings.",
        "Result provider/request/account/model mismatch, stale/late timestamp, model_construct invalidhash/lockdown/outcome invariants and unsupportedAPI provider reject safely. Opaque invalid output_json may pass B1 transport and is explicitly not a B2validdecision; a dedicated test demonstrates no false READY/decisionauthority.",
        "No mutablecaller binding/state/request changes after selection may donate anotherprovider identity for the same attempt. Snapshot selected native ID/request/binding before fake call. Public fixederror text/context/ownframe cleanup with synthetic canaries. No shell/subprocess/socket/http/credentialpath imports or writes.",
        "Fresh focused statics/newtests A/Bx64+ARM on existing pinned images/networknone/defaultHOME/no account/rootrepomount. Candidate/source closure pins and actual moduleimportpaths prove no currentrepo import. Newmodule only; no existing B1-B5 tests rerun. Small meaningful causal controls for noReady gate, identity, deadline, role, installed-to-readypromotion, firstseat policy and no extra calls.",
    ],
    "non_goals_and_owner_debts": [
        "No productionREADY computation or new ProviderBook/state machine. Future B7 must combine enabled/admin/terms/account/canary/budget/cooldown/deadline and attested identity under exactexisting plan. Statusreports can carry observations, not authority.",
        "No actual provider adapter implementation for Grok/Copilot/Kimi/DeepSeek; B13/B14/B15 specs/prep/classifiers/fixtures/quotas/cancel/resource/signin/gates still required. Claude/AGY realrunner B6 remains separate. Fakeallproviders test does not claim missingadapters installed.",
        "DeepSeek FREE-only decision is not representable as DEEPSEEK_PREPAID productionenabledstate today. Keep productionSeatStateFalse and do not add paidplan or infer freegrant. Root later reconciles source plan/guards inside claimed B15 work after genuine runtimefeasibility.",
        "No productionfallback/repair/quota ledgers/journal/accountswitching/portal or budgetpolicy. No network/CLI/accountsecret access, executable launch, signer/order/riskmodel authority, actual source/docs/memory/git/grant/MANIFEST/router edits. Existing wholefreeze and sharedclaim respected.",
    ],
    "evidence_pins": pins,
    "no_action": "Proposal/builder only. Read-only source AST/text review, no imports/runtime/tests/model/account or network calls. Parent review requested because readiness owner not implemented; no new userpolicy decision is required for this bounded fake transport scope.",
}
for p, value in pins.items():
    assert sha(project / p) == value["sha256"]
out = here / "provider-dispatch-next-scope-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(proposal, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
