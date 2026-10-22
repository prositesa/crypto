"""Read-only next-context assessment and CPython-only proof pins."""
from pathlib import Path
import ast
import hashlib
import json

here = Path(__file__).resolve().parent
project = here.parents[2]
audit = project / ".cache/ai-tools/provider-subscription-audit-20261021"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
proposal = here / "precall-grounded-context-next-scope-root.json"
assert sha(proposal) == "f81b640e8506d44ec3a5f406225548e6c40b0d3e54948da81f23636d3f7e1647"
locations = {}
for relative, wanted in {
    "src/trader_domain/brain_outputs.py": {"_checked_call", "parse_output", "GroundingPolicy", "GroundingPolicy.__post_init__"},
    "src/trader_domain/brain_pack.py": {"EvidencePack", "EvidencePack.content_sha256", "EvidencePack.symbol_names", "EvidencePack.facts_of", "pack_bytes"},
    "src/trader_domain/brain_wire.py": {"BrainCallRequest", "BrainCallRequest._consistent", "_utf8_capped"},
    "src/trader_domain/canonical_json.py": {"canonical_bytes", "canonical_sha256"},
    ".cache/ai-tools/provider-subscription-audit-20261021/grounded-transport-v1/source/src/trader_harness/providers/grounding.py": {"validate_transport_output", "GroundingContractError", "_request", "_result"},
    ".cache/ai-tools/provider-subscription-audit-20261021/provider-dispatch-v2/source/src/trader_harness/providers/dispatch.py": {"dispatch_role_once"},
}.items():
    path = project / relative
    tree = ast.parse(path.read_bytes())
    found = {}
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            if node.name in wanted:
                found[node.name] = {"line": node.lineno, "last_line": node.end_lineno}
            if isinstance(node, ast.ClassDef):
                for member in node.body:
                    key = node.name + "." + getattr(member, "name", "")
                    if key in wanted:
                        found[key] = {"line": member.lineno, "last_line": member.end_lineno}
    assert set(found) == wanted
    locations[relative] = {"sha256": sha(path), "bytes": path.stat().st_size, "definitions": found}
probe = here / "precall-context-lifetime-probe-linux-01a16039"
receipt = json.loads((probe / "receipt.json").read_bytes())
assert receipt["exit"] == 0 and receipt["network"] == "none"
assert receipt["probe_sha256"] == sha(probe / "probe.py")
for stream in ("stdout", "stderr"):
    assert receipt[stream + "_sha256"] == sha(probe / (stream + ".txt"))
assert receipt["proof"]["python"] == "3.14.8" and receipt["proof"]["machine"] == "x86_64"
assert len(receipt["proof"]["rows"]) == 4 and all(row["pass"] for row in receipt["proof"]["rows"])
externalpaths = [proposal, here / "paired-prompt-evaluation-contract.json", audit / "provider-dispatch-v2/packet.json", audit / "provider-dispatch-v2/root-review-01a16039.json", audit / "grounded-transport-v1/packet.json", audit / "grounded-transport-v1/root-review-01a16039.json", audit / "pack-snapshot-api-assessment-01a16039.json", audit / "pack-snapshot-api-run0001/receipt.json", audit / "pack-snapshot-error-phase-run0001/receipt.json", *sorted(p for p in probe.iterdir() if p.is_file()), Path(__file__).resolve()]
pins = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in externalpaths}
report = {
    "status": "READ_ONLY_DESIGN_REVIEW_BOUNDED_PRECALL_OWNER_RECOMMENDED_PENDING_ROOT_IMPLEMENTATION_GRANT",
    "reviewed_proposal_sha256": sha(proposal),
    "product_execution": False,
    "candidate_implementation": False,
    "conclusion": "The existing private _checked_call is the smallest exact context seam. It can reject invalid caller context before transport without any fabricated modelanswer, parsercall or duplicate role/schema registry. A new cache owner wrapping the reviewed B2 validator can fill the original-context lifetime gap. All public methods need the same closed-checker/cleared-raising-frame boundary, including outbound copies and inspection. No concrete productpolicy decision is needed for this pure cache slice, but root must grant its exact2newfiles and explicit private-helper dependency before implementation.",
    "seam": {
        "reuse": "Directly import the unchanged existing trader_domain.brain_outputs._checked_call in CACHE context.py and call it with held_request.output_schema_id, held_request, held_pack, held_symbol. It already checks knownschema, requestDECISION, marketSHA+shortref, existing schema-role set and packcandidate/forecastsymbol consistency. Preserve raw original brain_outputs byteexact; document privateAPI dependency/futureplacement review rather than promote a new public L0 API or reproduce _ROLES.",
        "additional_precondition": "For ADVISOR/DECISION (anything other than existing FORECASTschema) require explicit native nonNone symbol BEFORE returning PreparedGroundedContext, matching reviewed grounding wrapper. Existing _checked_call then proves membership and forbids symbol for FORECAST. Exact SchemaMode/GroundingPolicy/Decimal guards and inherited GroundingPolicy range remain existing behavior.",
        "bound_provider": "B1 request has no provider field; exact native supplied ProviderId is held as expectedresultprovider, as reviewed B2. Do not claim deriving provider from the opaque requestID or add a new semantic ID formula. Existing result identity/deadline checks run later in validate_transport_output.",
        "no_fake_answer": "Preparation invokes neither parse_output nor validate_transport_output with synthetic result/answer. It calls only context checker after detachment, plus canonical hashes. Test parse/provider counters remain0 for valid and rejected preparation.",
    },
    "recommended_minimal_api": {
        "factory": "prepare_grounded_context(bound_provider,request,pack,*,mode,symbol,policy=DEFAULT_GROUNDING)->PreparedGroundedContext",
        "methods": ["outbound_request()->fresh strictly validated BrainCallRequest", "validate_result(result)->existingParsed|Abstain", "inspection()->fresh frozen primitive-only GroundedContextView"],
        "retention": "Private held request/pack/policy are detached once at factory and never returned. Store no caller models/maps/bound methods/closure from caller. No result/Parsed/Abstain cache or external resource is retained. Repeated validation is explicitly pure and permitted; it does not count/authorize realcalls or consume quota. No close()/wiping guarantee is necessary or implied for Python immutable strings/librarycopies.",
        "surface": "Fixed PreparedGroundedContext repr without raw request/pack text. Frozen inspection fields contain native IDs/enums/numbers/hashes only; produce a fresh value view so public inspection mutations cannot replace private owner metadata. Ordinary Python privateattributes/frozen dataclasses are ownership conventions, not security against introspection/object.__setattr__/monkeypatch or concurrent mutation of internals.",
        "own_errors": "Prefer reuse reviewed GroundingContractError with original5closedcodes rather than invent another error taxonomy. Factory INPUT for native/snapshot/policy refusal, CONTEXT for exact _checked_call ValueError or requiredcandidate refusal, UNAVAILABLE for unexpected helper failure. validate_result preserves only exact existing GroundingContractError.code after native closedcode checking; other failures fixedUNAVAILABLE. Outbound/inspection errors likewise closed and must leave valid prepared owner usable. Root may choose an equivalent cache-private error type, but no foreigntext/context may escape.",
    },
    "capture_and_lifetime": [
        "Factory exactnative ProviderId/BrainCallRequest/EvidencePack/SchemaMode/GroundingPolicy, nativeDecimal and native str|None symbol guards before unknownprotocol. Rebuild request using exact knownfields/strict original B1 validation. Pack dump warnings=error to native nested tree, then strict EvidencePack validation; clear tree and offered inputs in finally. Existing installedpackage receipts already prove warning suppression/domaindetachment, not arbitrarycallback-free/unbounded allocation isolation; do not rerun old75 suite.",
        "Capture and validate all context before returning owner, then compute fixed primitive inspection from those held native snapshots. No later method rereads caller request/pack/policy or previous outboundcopy. Each outbound request is a new strict reconstruction of private original request, not the original and not a prior outbound object. Frozen B1 models remain mutable through Python introspection, so alias removal must be real.",
        "A fixed exception raised from None inside a method still retains self and raw offered inputs in its owned traceback, and __context__ may still contain the foreignexception. Use a private checker that catches failure and returns only closedcode plus optionalanswer; it must return normally. The public method/factory deletes self/allofferedparameters and clears temporary private refs before calling a separate fixed _refuse outside any except handler. Do not retain a boundmethod variable or closure over the owner in the raisingframe.",
        "Apply that boundary to validate_result, outbound_request and inspection, not only post-call validation. Do not wipe/destroy the owner merely to hide its failure traceback; it remains usable after badresult/copyrefusal. Parser returned Abstain.message is unchanged INTERNAL boundedrepairdata and may include answered samples; wrapper exceptions are the only fixedprivacy claim. Caller-owned frames, returned Parsed content, arbitrary introspection and immutablememory erasure are outside scope.",
    ],
    "hash_contract": {
        "market": "held_pack.content_sha256() is original common marketdigest, and held_pack.pack_ref its existing shortref; unchanged frozen productwire. It excludes SelfReview andsections bydesign.",
        "full_pack": "SHA256(existingpack_bytes(held_pack)) includes the complete supplied canonical pack with SelfReview/sections. A warnings=error dump passed to existing canonical_bytes gives identical bytes for valid strictdetached snapshot; verify exact equivalence in focused newtest. Do not change existing pack_sha256 or call marketdigest a role-visible inputhash.",
        "texts": "Separate system_text_utf8_sha256/user_text_utf8_sha256 hash the strict held B1 strings' exact UTF8 bytes without normalization; B1 already rejects surrogate/oversize text. Inspection includes explicit supplied mode/candidate/policy and callidentity. Optional canonical request-fields hash must be named as such; no need to invent it for minimal slice.",
        "limit": "Neither fullpackcanonicalhash nor pertexthashes proves user_text contains that pack, prompt assembly/cardprojectcontext membership, providerdelivery or exact final CLI/API payload framing. Paired-evaluation contract still needs actual delivered role-visible request bytes and declared non-card input comparison at B8 owner. No equality/provenance/availability/semantictruth/quality/risk authority inferred.",
    },
    "focused_verification_for_future_grant": [
        "Genuine original typed synthetic request/pack; prepare once, fakecall mutates original request/nestedpack/maps and outbound fields, result validates only original expected identity/deadline/evidence. Twooutboundcopies neither alias original/private nor eachother; mutating one never rebinds context or inspection.",
        "Preparation rejects invalidschema/role/PROBE/marketSHA/ref/forecastsymbol/absent or unknownnonforecastcandidate before anyparse/providercall. Existing _checked_call reused once, existingparse_output never invoked to certify context. Constructed nestedinvalidpack/warnings/errors use strict B1/B2 refusal, noemittedwarnings/rawcanary.",
        "Same marketSHA with valid differingSelfReview/sections has different fullpackhash; changed exact system/user bytes changes matchingtexthash; originalcaller mutation leavesview stable. No raw text/models/private snapshots exposed by methods/view/repr.",
        "Existing parse_output through validate_transport_output returns unchanged Parsed/Abstain semantics for valid/invalid/ungrounded/NO_TRADE/transportABSTAIN. Returning/validating again has nohiddenprovider/status/routing/retry/clock/quotacount operation. B1 OK alone remains insufficientB2.",
        "Capture exceptions from EACH publicmethod/factory with held validowner reference. Inspect context.py-owned frames only: self/owner/request/result/pack/policy/tree/temporaryboundmethod/closure refs absent orNone and rawcanary absent; foreign __context__/__cause__ absent. Preparedowner remains unchanged/reusable after refusal. Small causalcontrols for alias capture/outboundalias/fullpackhash/contextchecker/candidate/ownedself retention; newmodule statics3/A/Bx64ARM only, no unchanged75/87 or domain suites.",
    ],
    "proof": {"path": (probe / "receipt.json").relative_to(project).as_posix(), "sha256": sha(probe / "receipt.json"), "result": "Fresh LinuxCPython3.14.8 x64/networknone/stdlbonly4proofs PASS: fromNonealone retainsowner/context; privateclosedchecker + cleared public validation/copyframe hidesownedrefs withoutdestroyingowner; ownerreusable/outboundcopydetached. No trader/Pydantic imports, no productimplementation/runtime orARM/Pydantic executionclaim. Prior host3.14.6 observation explicitly separated inreceipt."},
    "remaining": "Rootgrant exact2newcachefiles/minimal existing dispatch+grounding closure/privatehelperdependency and refusalmap; then newimplementation+focused proofs. ActualB6/B8 requestowner/transportdelivery/routing/readiness/nativecurrentness/secretlifecycle/pairedcollection/runtimegrant remain pending. No actual source/docs/memory/grants/git/MANIFEST/router/provider/model/account/network action from this review.",
    "source_locations": locations,
    "evidence_pins": pins,
}
out = here / "precall-grounded-context-independent-review-linux-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
