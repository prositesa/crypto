"""Read-only next B2 seam proposal from exact actual source and existing plan."""
from pathlib import Path
import ast
import hashlib
import json

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
files = ["src/trader_domain/brain_wire.py", "src/trader_domain/brain_outputs.py",
         "src/trader_domain/brain_pack.py", "src/trader_domain/brain_catalog.py",
         "src/trader_domain/brain_ensemble.py", "tests/unit/brain/pack_builders.py",
         "tests/unit/brain/test_outputs.py", ".cache/brain-design/PLAN.md",
         ".cache/ai-tools/provider-subscription-audit-20261021/provider-dispatch-v2/packet.json"]
pins = {name: {"sha256": sha(project / name), "bytes": (project / name).stat().st_size} for name in files}
locations = {}
for name in files:
    if not name.endswith(".py"):
        continue
    tree = ast.parse((project / name).read_bytes())
    wanted = {"BrainCallRequest", "BrainCallResult", "EvidencePack", "parse_output", "_checked_call",
              "_grounding_fault", "_refs_fault", "_forecast_fault", "_advisor_fault", "_decision_fault",
              "Parsed", "Abstain", "GroundingPolicy", "structured_view", "evidence_pack", "call_request"}
    locations[name] = {node.name: {"line": node.lineno, "end_line": node.end_lineno} for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in wanted}
proposal = {
    "status": "READ_ONLY_NEXT_B2_TRANSPORT_TO_GROUNDED_OUTPUT_SCOPE_FOR_ROOT_REVIEW_NO_IMPLEMENTATION",
    "recommendation": "One pure post-transport composition function, validate_transport_output, reusing actual B1 messages, actual EvidencePack and existing parse_output. It consumes an original caller-owned captured request/pack plus one supplied transport result. It does not call a provider, build a pack, route, derive READY, repair, or make a tradingdecision. This is the smallest demonstrable next top-down seam after cache dispatch, under existing B2/B6/B8 tasks; no new phase/schema/registry or productpolicy.",
    "existing_source_facts": [
        "brain_wire.BrainCallResult OK checks output text/hash/outcome/lockdown consistency, but explicitly says output_json is extracted and NOT YET VALIDATED; '{}' therefore can pass B1. request has no provider_id field, so caller must supply selected bound_provider explicitly.",
        "brain_outputs.parse_output(raw,schema_id,request,pack,mode,symbol,policy) first calls _checked_call: schema/request match, DECISION purpose, full request.pack_sha256==pack.content_sha256 and shortref match, role belongs to schema, optional candidate symbol belongs to pack. Caller-context mismatch raises ValueError; malformed model answer returns existing Abstain.",
        "Actual B2 grounding checks echoed pack_ref, full forecast symbolcoverage, every cited section, advisor role and candidate symbol, forecast/decision entry markdeviation plus PERCENT_PRICE band and advisor geometry. It returns existing Parsed or Abstain; no source changes needed to implement these checks.",
        "EvidencePack.seal accepts original typed SymbolFacts, checks closedbars, sections, contentreference and64KiB canonical size. SelfReview is existing code-built data; it is excluded from market content SHA but included in whole64KiB pack. New seam must preserve this existing distinction, not redefine digest or invent data.",
        "Parsed means existing schema/grounding checks passed; it does not prove model identity/source attestation, currentmarket freshness, causal predictive quality, opportunity edge, providerREADY, rolequorum, strong FINAL/RISK, risk limits or permission to execute. These remain B5/B7/B8/B9/SI/P4 owners.",
    ],
    "chosen_api": {
        "signature": "validate_transport_output(bound_provider:ProviderId, request:BrainCallRequest, result:BrainCallResult, pack:EvidencePack, *, mode:SchemaMode, symbol:str|None, policy:GroundingPolicy=DEFAULT_GROUNDING)->Parsed|Abstain",
        "location": "Future CACHE candidate grounded-transport-v1/source/src/trader_harness/providers/grounding.py plus only new test_grounded_transport.py and immutable minimalclosure. Placement is cache-only and remains subject to future B6/B8 ownership/import/grant review, not an approved core-toharness dependency.",
        "why_not_combined_dispatch": "No external call in this boundary. Current dispatch returns one detached result but intentionally does not return its private request snapshot. A future composition owner must hold its original request/pack snapshot BEFORE invoking transport and supply that captured context here, rather than reread mutable caller maps/models after callback. This proposal does NOT silently change dispatch APIs or claim a complete callback-safe dispatch+grounding root. A later pre-call context holder can be separately reviewed if the application owner needs one.",
        "provider": "Exact native existing ProviderId required, result.provider_id must equal selected bound_provider. Never choose ID from output JSON, model_reported, status capabilities, installed binary or catalog order.",
        "request_result": "Strict detached known-field reconstruction of exact native BrainCallRequest/BrainCallResult/CallUsage, reusing dispatch's proven no-model_dump-warning strategy. Compare request_id/account_id/model with held request and require received<=held deadline. Existing B1 start<=received/domain rules apply. No new now/clock claim: supplied now lowerbound and before-call deadline remain dispatch owner responsibilities.",
        "pack_snapshot": "Require exact native EvidencePack. Use existing Pydantic model_dump(mode='python',warnings='error') into a private native tree, then EvidencePack.model_validate(tree,strict=True) so nested constructed/mutated model data is revalidated and detached. warnings='error' is essential: no warning containing offered values may be emitted. Own exceptions are swallowed and fixed after cleanup. This is a snapshot using existing schema, no wire/canonical format change. Before implementation verify pinned package accepts this exact API, and tests must prove invalid nested model data refuses without emitted warning. Do not claim adversarial unbounded-model allocation or arbitrary Python object isolation.",
        "policy": "Exact native existing SchemaMode and GroundingPolicy, fresh GroundingPolicy from held exact Decimal value; inherited DEFAULT_GROUNDING and existing allowedrange only. mode and symbol explicit so this seam cannot silently select EXTRACT, a provider's model capability, or a different candidate. None is correct for FORECAST; caller supplies actual candidate for advisor/FINAL.",
        "transport_abstain": "After strict B1 reconstruction and identity/deadline validation, ABSTAIN returns existing Abstain with same closed BrainReason and constant 'transport abstained' message, no parse_output, no manufactured answer/NO_TRADE, no retry/fallback. This does not certify a B2 context when there was no answer; never returns Parsed. Existing B7 may later consume the original transport metadata/reason separately.",
        "ok": "For B1 OK invoke actual parse_output exactly once with result.output_json, held request.output_schema_id/request, originalcapturedpack, explicit mode/symbol and inherited policy. No alternate JSON parser, schema/role map, grounding arithmetic, invented EvidencePack or repair. Return original existing Parsed/Abstain semantic types unchanged.",
    },
    "closed_stage_table": [
        {"stage": "INPUT", "reject": "Wrong exact native boundary classes/mode/policy/symboltype", "result": "New cache-private fixed GroundingContractError(INPUT), raised outside foreignhandlers."},
        {"stage": "SNAPSHOT", "reject": "Strict known-field B1 request/result/nestedusage or nested EvidencePack snapshot refuses; policy native Decimal/range refuses", "result": "Fixed GroundingContractError(INPUT) after own params/temp refs cleared; no raw exception/warning/output."},
        {"stage": "IDENTITY", "reject": "provider/request/account/model mismatch", "result": "Fixed GroundingContractError(IDENTITY). No providerresult rewrite."},
        {"stage": "DEADLINE", "reject": "received after held requestdeadline", "result": "Fixed GroundingContractError(CHRONOLOGY); no hostclock read or source-time attestation."},
        {"stage": "TRANSPORT_ABSTAIN", "reject": "Not an output-validation error", "result": "Existing Abstain(original closed reason,'transport abstained'), parsecalls0."},
        {"stage": "B2_PARSE", "reject": "Callercontext ValueError from actual parse_output's original schema/request/pack/role/candidate checks", "result": "Fixed GroundingContractError(CONTEXT). Own foreignexception context/cause/refs cleared. No caller mistake rewritten as model INVALID_OUTPUT."},
        {"stage": "B2_PARSE", "reject": "Existing parser returns INVALID_OUTPUT/AMBIGUOUS_OUTPUT/UNGROUNDED_OUTPUT/OUTPUT_TOO_LARGE", "result": "Return existing Abstain as-is; never promote toParsed or NO_TRADE. No repaircall here."},
        {"stage": "B2_PARSE", "reject": "Unexpected ordinary parserexception", "result": "Fixed GroundingContractError(UNAVAILABLE), no output/context echo; no broad successful fallback."},
        {"stage": "B2_PARSE", "reject": "None", "result": "Return existing Parsed unchanged. Still no risk/provenance/execution authority."},
    ],
    "privacy_boundaries": [
        "New wrapper exception text/code/cause/context and owned candidate locals are closed and cleared before refusal. No raw prompts/result/pack/model refs in owned exceptionframes; callerframes excluded. Immutable copies and library internals are not eraseable guarantees.",
        "Existing B2 Abstain.message intentionally contains a printableASCII <=200char validator/grounding message and may quote <=40char answeredvalue samples for repair/selfreview. This returned data is NOT a secret-free public log/UI guarantee. Preserve existing semantics and label it internal repair data; do not claim transport privacy sanitizes these messages or invent masking policy.",
        "B2 free-text cleaning/structured_view already ensure free text does not become decision numbers/enums. New seam only routes to the existing checker; it cannot establish truth of prose, promptbias removal, selfcritique quality, or automaticlearning authority.",
    ],
    "focused_new_verification": [
        "Copy the exact accepted immutable minimalclosure plus raw existing tests/unit/brain/pack_builders.py and package markers only if needed. No old test_outputs/test_pack suites or conftest executed. Test facts are explicitly synthetic original typed fixtures sealed by real EvidencePack; production API never constructs a replacementpack or marketsnapshot.",
        "One fake dispatch transport produces fully valid B1 OK '{}' with correct outputSHA. Passing that one result and actual original request/typedpack to wrapper yields B2 INVALID_OUTPUT, never Parsed. Replace only output with original validforecast fixture/hash => Parsed with actual expected symbolrefs/prices. Demonstrates B1OK != validated answer without claiming modelquality or READY.",
        "Grounding integration controls: schema-valid wrongpack echo, unknownsection, missing/extra symbol, mark/band price outside existing policy produce UNGROUNDED_OUTPUT. Advisorwrongrole=>existing INVALID_OUTPUT, candidate mismatch=>UNGROUNDED; callerpack/schema/role mismatch=>closed CONTEXT. Test DECLARED NO_TRADE stillParsed but not permission totrade.",
        "Transportidentity/hash/lockdown invalidity is rejected before B2 parser (spy0); ABSTAIN preservesreason withparse0 andcall0, no fabricated answer. Strict mutated nestedpack/usage refuses; warnings captured and must contain no syntheticcanary. Explicitmode/policy/candidate passed unchanged to realparser.",
        "Private fixederror rendered/cause/context/ownedframe refs checked after snapshot/context/parser refusal. Do not assert existing returned parsermessage is raw-free; assert only original bounded internal-data semantics.",
        "Test application owner holds request/pack before fake transport; mutate calleroriginalrequest/maps during fakecall and prove supplied precaptured context remains selected. Do not claim new pure wrapper itself provides a missing pre-call ownership mechanism or isolates arbitrary frames/global mutation.",
        "Statics3, only new focusedmodule A/Bx64+ARM on pinned existing images/networknone/privateclosure; freshsmall causalcontrols bypassparse/B1identity/wrongpack/substitutedcandidate/foreigncontext. No unchanged83/87/old brain suites rerun absent new failure.",
    ],
    "future_owner_debts": [
        "B8 actual code-built MarketFacts/EvidencePack, prompt charter and rolecards, original per-call private context capture and immutable journal. No fabricatedpack on real adapter calls; no late reread of mutable callerrequest after externalcallback.",
        "B6/B7 actual adapters/link/providerbook/adminenabled/terms/account/canary/quota/budget/deadline states and cancellation. Status mechanism remains separate from actualREADY. All8provider test IDs remain hypothetical; DSHv6 installedFalse/FAILED.",
        "B5 model capability/report identity and SI attestation/provenance, P4 risk hard limits, B4/B9 actual roledebate/diversity/FINAL/RISK veto and admission, Opportunity/CC/Autopsy/Lessons/calibration. Schema-valid output never grants these powers or changes thresholds.",
        "Existing append-only advisorround/peercritique/FINALactionproposal extensions remain future owner tasks; this proposal changes no frozenwire/output schema/golden or plan numbering. No automatic rejection/learning rule added from latest qualitylist.",
    ],
    "source_locations": locations,
    "evidence_pins": pins,
    "no_action": "Read-only AST/text source and existingfixture inspection; one proposal/builder in existing logicalcache. No implementation/runtime/provider/account/network/CLI/model or actual source/docs/memory/git/grant/MANIFEST/router edits. Parent scope review required before any new candidate.",
}
out = here / "grounded-transport-next-scope-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(proposal, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
