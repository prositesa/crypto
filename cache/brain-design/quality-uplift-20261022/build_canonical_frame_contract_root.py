"""Source-only next owner contract, no imports of product or test execution."""
import ast
import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
names=['src/trader_domain/brain_context.py','src/trader_domain/brain_grounding.py','src/trader_domain/brain_wire.py','src/trader_domain/brain_pack.py','src/trader_domain/brain_outputs.py','src/trader_domain/brain_records.py','src/trader/agent/__init__.py','tests/unit/brain/test_brain_context.py','tests/unit/brain/test_brain_grounding.py','tests/unit/brain/test_wire.py','tests/unit/brain/pack_builders.py','tests/architecture/rules/contracts.py','tests/architecture/rules/scope.py','.cache/brain-design/quality-uplift-20261022/precall-b6-b8-integration-next-scope-linux-01a16039.json','.cache/brain-design/quality-uplift-20261022/role-cards-bp2-quality-candidate.json','.cache/brain-design/quality-uplift-20261022/paired-prompt-evaluation-contract.json','.cache/brain-design/PLAN.md']
pins={n:sha(root/n) for n in names}
assert pins['src/trader_domain/brain_context.py']=='e2c231d866113e03e0abab1b3c6520bb2ff8cb83abd5073171145903d781d8af'
assert pins['src/trader_domain/brain_grounding.py']=='d1c1331361f5d56e654429ba7f266d5ff88d91fbad19227db63f900863130e2d'
anchors={}
for n in names:
    if not n.endswith('.py'):continue
    tree=ast.parse((root/n).read_bytes())
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in {'prepare_grounded_context','outbound_request','inspection','validate_result','validate_transport_output','LinkFrame','encode_frame','decode_frame','frame_length','AiCallRecord','_checked_call'}:
            anchors[n+'::'+node.name]={'line':node.lineno,'end_line':node.end_lineno,'ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()}
contract={
 'status':'READ_ONLY_NEXT_APPLICATION_OWNER_CONTRACT_NO_IMPLEMENTATION_GRANT',
 'root_session':'01a16039-a535-7ca0-9f5f-3036fa31388a',
 'scope':'Same R11/quality continuation; original actual980/SAME2/981 whole freeze untouched. Cache owner design only.',
 'existing_work_reused':'Actual canonical context+grounding139 focused accepted; old cache precall63/dispatch87 not repeated or donated. Current combined whole354b still running; no component acceptance inferred.',
 'problem':'Canonical context binds supplied snapshots, but actual application has no B8 send boundary. The next bounded proof can bind exact immutable B1 bytes handed once to an injected fake byte port without claiming real delivery or creating the entire runner/server.',
 'placement':{
   'two_prospective_delta_paths':['source/src/trader/agent/brain/framed_exchange.py','source/tests/unit/brain/test_framed_exchange.py'],
   'owner':'Core application B8, using canonical L0 brain_context/brain_grounding/brain_wire. External callback ownership does not belong to pure L0 and must not introduce agent->harness imports. Parent package initializers are original bytes where present; at most one NEW docstring-only brain/__init__.py must be declared separately if canonical package policy requires it, never silently count it inside two files.',
   'no_clone':'No second B2 parser, context, provider registry, wire codec, frame protocol, admission rule, charter, journal record formula or compatibility shim.'
 },
 'proposed_api':'exchange_prepared_frame_once(prepared: PreparedGroundedContext, exchange_frame: Callable[[bytes], bytes]) -> private GroundedFrameExchange; callback is a trusted injected fake byte port during this proof only.',
 'owned_sequence':[
   'Before port: exact canonical PreparedGroundedContext type and callable shape; obtain a fresh outbound_request once plus inspection; the context is captured by its original owner BEFORE any external activity. Do not recapture caller request/pack after port.',
   'Encode that copy using unchanged LinkFrame(CALL_REQUEST, request) and encode_frame. Original purpose DECISION check and header/cap/canonical schema remain exact. PROBE purpose must refuse before the fake port rather than being rewritten as DECISION.',
   'Hash the entire exact immutable native request bytes, including the original four-byte header; hand that same object exactly once to the injected port. No local fake success/result, retry, fallback, repair, account/provider selection, clock or quota call.',
   'Require exact native response bytes and original MAX_FRAME_BYTES+FRAME_HEADER_BYTES bound before decoder; use unchanged decode_frame with only CALL_RESULT accepted. Header mismatch, noncanonical JSON, duplicate keys, wrong verb/purpose, bad models and existing limits retain original refusal semantics; never substitute a second parser.',
   'Validate decoded BrainCallResult through the same prepared context validate_result. Preserve actual Parsed or Abstain result and existing identity/chronology/context errors. No fabricated provider ABSTAIN on port/decode failure.',
   'Return separate request_frame_sha256, response_frame_sha256, supplied context inspection and fresh decoded result/checked output DTOs in a fixed-repr owner result. Typed nested DTOs are caller-owned data and may include INTERNAL answer/repair text; frozen shell is not deep immutability or public-log safety.',
   'On ordinary failure raise fresh fixed GroundingContractError only after clearing owned prepared/callback/bound-method/request/response/decoded/result/foreign-exception aliases. Preserve process-control BaseException; do not promise erasure of caller frames, immutable strings or arbitrary introspection. No outbound callback access to private context state is part of the typed ownership model.'
 ],
 'fixed_error_contract':{'INPUT':'Bad exact owner or port shape; no call.','UNAVAILABLE':'Port exception, wrong response bytes or original B1 frame refusal; one call at most.','existing_closed_codes':'Preserve original exact GroundingContractError IDENTITY/CHRONOLOGY/CONTEXT/INPUT/UNAVAILABLE as applicable; no new provider state or exception text.'},
 'hash_semantics':'Full request/response frame hashes are new proof facts only. They do not replace market_pack_sha256 (excludes SelfReview), full-pack canonical SHA, per-text hashes, charter SHA, role-card SHA or undefined AiCallRecord.prompt_sha256 formula. Supplied request texts are not proof that full pack was assembled into them or seen by a CLI/model.',
 'causal_and_runtime_plan_families':[
   'One real existing encode/decode positive roundtrip using dummy forecast evidence and synthetic result; request hash is the same captured byte object handed to fake port, response hash covers returned frame.',
   'Original caller request/pack DTO mutation after prepare and before/inside port cannot redirect owned context; no private-attribute/introspection isolation claim.',
   'Mismatched request/account/provider/model, late result, wrong pack reference and malformed B2 facts use unchanged canonical validation; no permissive decoder or fresh caller snapshot.',
   'Transport ABSTAIN versus OK+parserAbstain versus OK+Parsed remain distinct; no invented journal record/state from the returned union alone.',
   'Probe-purpose input refuses before zero calls; fake port raises after one call; response subclasses/bytearray refuse before protocols; B1 boundary wrong verb/version/header/cap/noncanonical/duplicate fields refuse.',
   'Independent request and response frame hashes react to changed exact frames while unchanged market SHA alone cannot stand in for full SelfReview context.',
   'Error text/repr/owned traceback locals retain no offered request/response/answer/callback object; active control exceptions preserve identity through owned cleanup; context remains reusable after ordinary failure.',
   'Fresh targeted causal variants: encode after callback/omit header from hash/send mutable DTO/reprepare from caller/postcall identity bypass/accept extra verb/convert port failure to fabricated ABSTAIN. No old63/75/87/139 donation and no arbitrary mutation-score goal.'
 ],
 'acceptance_before_any_actual_use':['Separately written source/test/initializer scope grant; freeze minimal current canonical closure and keep every old source byte exact.','Source/AST/import/HYG/scope and Ruff/format/strict preparation; root and independent review before any fresh functional proof.','Then separately granted fake-only focused Linux A/B x64/ARM plus finite meaningful causal variants; no accounts, models, sockets or deployment.','Actual application adoption requires canonical package/import/scope checks and authoritative combined gate under its own reviewed claim. Full B6/B7/B8 lifecycle/grants/journal/provider health remain explicit blocking work.'],
 'hard_limits':'No SOURCE/PASS/READY/STRONG/delivered-to-provider/model/knowledge-time/quorum/risk/execution/economic authority. No current UTC or exchange time invented; dispatch admission lower bound and full call chronology still owned by absent application lifecycle. No model/account/paid/quota-reset/SSH/mail/automation/network action.',
 'source_pins':pins,'source_AST_anchors':anchors,
 'implementation_or_runtime_executed':False
}
out=here/'canonical-frame-exchange-next-contract-root-20261022.json'; assert not out.exists(); out.write_text(json.dumps(contract,indent=2)+'\n',encoding='utf-8')
assert all(sha(root/n)==d for n,d in pins.items())
print(json.dumps({'path':str(out),'sha256':sha(out),'pins':len(pins),'AST_anchors':len(anchors)}))
