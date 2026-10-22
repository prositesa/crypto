"""Independent finite contract challenge, using local source reads/AST only."""
import ast
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
assert ROOT.name=="CRYPTO"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
contract=HERE/"coin-m-funding-knowledge-capture-next-contract-worker-01a16039-v2.json"
assert sha(contract)=="fbb568beee5a9f92232a2e44abc219461994df5c6622693fa2a63fc131a6a717"
offered=json.loads(contract.read_bytes())
allpins={**offered["source_pins"],**offered["support_pins"],**offered["old_test_pin"]}
for relative,pin in allpins.items():
 assert sha(ROOT/relative)==pin["sha256"]

def anchor(relative,owner,name):
 tree=ast.parse((ROOT/relative).read_bytes(),filename=relative)
 body=tree.body
 if owner:
  body=next(n for n in body if isinstance(n,ast.ClassDef) and n.name==owner).body
 fn=next(n for n in body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
 return {"path":relative,"qualified_name":("" if owner is None else owner+".")+name,"line":fn.lineno,"end_line":fn.end_lineno,"whole_AST_sha256":hashlib.sha256(ast.dump(fn,include_attributes=False).encode()).hexdigest()}

anchors=[
 anchor("src/trader/adapters/base/transport/httpx2_transport.py","Httpx2Transport","send"),
 anchor("src/trader/adapters/base/transport/httpx2_transport.py","Httpx2Transport","_guarded"),
 anchor("src/trader/adapters/base/transport/httpx2_transport.py","Httpx2Transport","_exchange"),
 anchor("src/trader/adapters/base/transport/httpx2_transport.py","Httpx2Transport","_send_on"),
 anchor("src/trader/adapters/base/transport/httpx2_transport.py","Httpx2Transport","_collect"),
 anchor("src/trader/adapters/base/transport/stdlib_transport.py","StdlibHttpTransport","send"),
 anchor("src/trader/adapters/base/transport/stdlib_transport.py","StdlibHttpTransport","_run"),
 anchor("src/trader/adapters/base/transport/stdlib_transport.py","StdlibHttpTransport","_execute"),
 anchor("src/trader/adapters/base/transport/stdlib_transport.py","StdlibHttpTransport","_read"),
 anchor("src/trader/adapters/base/transport/stdlib_transport.py","StdlibHttpTransport","_receive"),
 anchor("src/trader/adapters/base/transport/stdlib_transport.py","StdlibHttpTransport","_collect"),
 anchor("src/trader/adapters/binance/client.py","ReadClient","_send"),
 anchor("src/trader/adapters/binance/client.py","ReadClient","_interpret"),
 anchor("src/trader/adapters/base/transport/factory.py",None,"create_transport"),
 anchor("src/trader_domain/clock.py","SystemClock","monotonic_ns"),
 anchor("src/trader/admin/ctl/market_source.py","BinanceMarketSource","__init__"),
 anchor("src/trader/admin/ctl/market_source.py","BinanceMarketSource","_check_risk_client"),
]
source6=[row["path"] for row in offered["production_delta"] if row["path"]!="src/trader/admin/ctl/market_source.py"]
new2=[row["path"] for row in offered["test_scope"]["new"] if row["path"]!="tests/unit/ctl/test_funding_history_observation_source.py"]
old1=[row["path"] for row in offered["test_scope"]["old"]]
assert len(source6)==6 and len(new2)==2 and len(old1)==1
report={
 "schema":"r11.funding_knowledge_capture.independent_contract_review.v1",
 "status":"CLEAR_FOR_ROOT_GRANT_ONLY_REVISED_FACTS_FOUNDATION9_NO_NATIVE_OWNER_IMPLEMENTATION",
 "reviewer":"r11_feasibility / independent source-only review / SAME root claim / 01a16039",
 "contract":{"path":contract.relative_to(ROOT).as_posix(),"sha256":sha(contract)},
 "direct_root_decision":"Root explicitly accepted KCF01 and selected honest six production acquisition-facts foundation plus NEW2 tests plus old public-surface test, nine paths. No admin native provenance claim or same-clock coordinate authority. This review records that scoped correction; the original V2 is immutable and has not been implemented.",
 "finding":{
  "id":"KCF01","classification":"SOURCE_DESIGN_BLOCKER_FOR_NATIVE_ADMIN_SCOPE_NOT_A_RUNTIME_REPRODUCTION",
  "problem":"Checking original classes/send/functions at admin entry and after await cannot prevent a foreign intermediate method or descriptor from being invoked during that await. Changing only collector bodies cannot validate a collector that has been replaced before its own entry.",
  "httpx_concrete_sequence":["Original Httpx2Transport.send enters original _guarded/_exchange/_send_on.","Original _send_on suspends in await client.send(...).","While suspended, replace Httpx2Transport._collect with a descriptor or replace the actual instance _collect attribute.","On original response arrival, original _send_on evaluates self._collect before entering any new _collect body. Descriptor/callable runs before admin's post-await recheck; a refusal after return does not undo its invocation."],
  "stdlib_concrete_sequence":["Original send/_run schedules original _execute on the worker.","Original _execute calls self._read, _read calls self._receive, and _receive calls self._collect after getresponse().","A late class/instance override at one of these edges runs on the worker before the new collector or admin postcheck. Shared Clock object identity and matching numeric readings do not exclude that donated execution."],
  "no_original_native_provenance_port":"The actual transport protocol/factory exposes ordinary send and generic supplied Clock; no existing held-original native observation dispatch port is present. require_clock_binding and _check_risk_client are graph checks with dynamic methods, not this missing transport proof.",
  "no_false_positive_claim":"This is an exact source control-flow counterexample, not executed mutation credit. No test/transport/network/product import was performed."
 },
 "revised_exact9":{"production_existing6":source6,"tests_NEW2":new2,"old_test_only_public_surface_addition":old1,"excluded_admin_source":"src/trader/admin/ctl/market_source.py","excluded_admin_test":"tests/unit/ctl/test_funding_history_observation_source.py"},
 "facts_foundation_contract":{
  "K_body":"Freeze one immutable bounded complete body in each original collector after existing head/cap/body-length checks; retain the SAME single original end Clock reading already used for elapsed_ms. Exact native int, not bool; arbitrary monotonic origin, no invented UTC/nonnegative epoch bound.",
  "K_page":"One supplied MarketClient Clock reading after accepted original JSON/status handling and complete history-page parsing. The generic source may use a different Clock; numeric order validates supplied values only.",
  "new_response_field":"Optional body_available_mono_ns default None; no optional native/current flag or type/hash authority. Preserve original response repr/status/body-length behavior.",
  "one_fetch":"ReadClient unsigned direct get_observed locally performs one request, admission, original _send and original _interpret, preserving status/ban/refund/header effects before refusing missing metadata. It returns only accepted decoded payload, K_body and direct immutable-body SHA. No via/session expansion or saved request/target/header/raw-response/body cache.",
  "market_and_domain":"Observed history method builds the existing bounded pure request/query, same CM endpoint/weight1/configured cap, and unchanged parser, then returns detached Page plus numeric events/hash. Domain validator exact types/int/order/ASCII digest and safe repr are representational checks only. All old Request/Row/Page semantics remain exact.",
  "qualification":"ALL output timestamps/hash/page associations are UNQUALIFIED supplied acquisition facts until a separate original native owner proves actual same-coordinate execution. Even K_body<=K_page, exact DTO types, original class names, loopback test setup or a direct body hash do not grant native chronology/currentness/financial authority.",
  "same_clock_language":"Remove V2's generic production-original-same-clock assertions from this first slice. A controlled test can deliberately compose the same clock and prove its fixture mechanics; the returned observation itself cannot certify that premise. No admin acquisition entry is included.",
  "unavailable_after_parse":"No late stamp to replace None. Bad/missing/backwards numeric metadata refuses only the observed method after the original HTTP side effects; existing old methods still operate under their original contract.",
  "no_promotion":"No FundingSample/as_of/B2/AI/current-source/risk/UTC/quality-root/history-CAS consumers or fields. Page remains explicit historical factual rows only."
 },
 "necessary_native_followup_cutset_not_implementation_scope":{
  "boundary":"Only the declared Python-native transport/client/parser/Clock composition is intended. Stdlib/httpx2 dependency internals and import system remain the explicit trusted model; no arbitrary FunctionType/default/closure/host interpreter rewriting isolation is promised.",
  "birth_anchor":"Original native class/function references must originate from reviewed pure metadata constructed by their defining source (or an existing trusted construction seam) before donor-overridable callbacks. Holding current vars(type(instance)) at first request is not that origin. A new module alias or matching function tuple supplied by the current graph is not authority by itself.",
  "owner_graph":"At native entry retain exact original source/bundle/market/raw-client/transport/Clock plus their native storage identities/settings/shared-budget and endpoint operands. Read raw instance/class namespaces safely before ordinary getattr, validate native string keys before get/lookups, reject method-shadow slots and custom descriptor donation before invocation. Recheck held graph across await.",
  "client_parser_clock":"Hold original observed market/read methods and every declared dispatch edge that may substitute request/send/interpret/complete parser or SystemClock.monotonic_ns. Use held unbound originals or validate immediately before each dispatch; entry-only validation does not survive await. Domain DTO/hash cannot replace that chain.",
  "transport_edges":"At minimum HTTPX _guarded/_exchange/_send_on/_collect and their client-creation/bounded-reader/clock edges, and STDLIB _run/_execute/_read/_receive/_collect plus its worker connection/remaining-clock edges need a reviewed held-original route. Fixing only _collect cannot prevent donation at its caller. The smallest final inventory must be demonstrated from the candidate call graph, not a blanket global registry.",
  "necessary_scope_addition":"Native proof therefore requires explicit changes beyond both _collect bodies: new held-original metadata and a native-only dispatch route or narrow predispatch guards in original callers/collector clock calls. Keeping all those old transport method bodies whole-AST exact while claiming no-donor execution is not currently justified.",
  "optional_httpx":"Do not eagerly import HTTPX2 for a STDLIB-only legacy construction. A future root must choose/review a lazy original implementation-registration/construction seam before the first dispatch. If that needs factory.py or clock_service.py beyond these seven proposed files, enumerate the new path first. No sys.modules/name-only/type-only certification or dynamic import camouflage.",
  "compatibility":"Unsupported generic/custom transport or clock means native acquisition unavailable only; existing bundle/ReadClient/market constructions remain lawful and must not fail merely because the new native path cannot certify them. No broad constructor rejection or reverse admin import.",
  "no_new_opaque_mechanism":"Use finite original references and lexical per-call context with named provenance; no second Root, generic permission registry, serializable token, current/latest cache or donated callback slot. Full native implementation requires its own exact source grant and negative no-call controls."
 },
 "compatibility_and_test_conditions":[
  "ReadClient and MarketClient original whole classes exact after removing only new methods/import deltas; old public-surface test gains one named method only.",
  "Original transport methods except _collect exact; collector inverse proves original head/cap/body-length checks and original single end sample/elapsed calculation/cleanup with no second read.",
  "Domain original whole AST exact after deleting new observation/imports; supplied record validation does not create source authority.",
  "Retain tests for one GET/shared original budget effects/cap/parallel A-B association/raw bytes hash differing from reserialization/parse-delay event separation/None/strict native int/order/digest/privacy.",
  "Real controlled original transports/SystemClock positives are useful event mechanics tests, never transferable current/native proof. No new admin tests or source-graph-rejection claim in facts scope.",
  "No implementation/runtime until root issues the revised exact9 grant. No scanner/architecture/limits exemptions or hidden additional path."
 ],
 "source_pins_read_exact":allpins,"finite_AST_anchors":anchors,
 "performed":"Local source bytes/UTF-8 reads, ast.parse/dump and hashes only; no checks, imports, collection, endpoint/network or runtime. No actual/HF/SAME2/memory/Git/sync/policy writes.",
 "native_owner_UTC_current_or_full_R11_acceptance":False,
}
out=HERE/"coin-m-funding-knowledge-contract-independent-review-r11-v1.json"
out.write_bytes((json.dumps(report,indent=2)+"\n").encode())
print(json.dumps({"review":str(out),"sha256":sha(out),"source_pins":len(allpins),"anchors":len(anchors),"granted_candidate_or_runtime":False,"recommended_production":6,"recommended_total_scope":9}))
