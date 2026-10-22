"""Approve only the source-backed unqualified facts slice, excluding the blocked native owner."""
import ast
import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
contract=here/'coin-m-funding-knowledge-capture-next-contract-worker-01a16039-v2.json'
assert sha(contract)=='fbb568beee5a9f92232a2e44abc219461994df5c6622693fa2a63fc131a6a717'
p=load(contract)
pins=p['source_pins']|p['support_pins']|p['old_test_pin']; assert len(pins)==20
assert all(sha(root/n)==v['sha256'] and len((root/n).read_bytes())==v['bytes'] for n,v in pins.items())
anchor_count=0
for n,anchors in p['ast_anchors'].items():
    tree=ast.parse((root/n).read_bytes())
    for name,row in anchors.items():
        found=[node for node in ast.walk(tree) if isinstance(node,ast.ClassDef|ast.FunctionDef|ast.AsyncFunctionDef) and node.lineno==row['line'] and node.end_lineno==row['end_line']]
        assert len(found)==1 and found[0].name==name.rsplit('.',1)[-1]
        assert hashlib.sha256(ast.dump(found[0],include_attributes=False).encode()).hexdigest()==row['ast_sha256']
        anchor_count+=1
assert anchor_count==33
peer=here/'coin-m-funding-knowledge-contract-independent-review-r11-v1.json'
assert sha(peer)=='9f8e963d0c0d9d4de1163dfbf691ca44db4ce67ebf51d171108888ba07c9ec44'
production=[row['path'] for row in p['production_delta'] if row['path']!='src/trader/admin/ctl/market_source.py']
tests=[row['path'] for row in p['test_scope']['new'] if row['path']!='tests/unit/ctl/test_funding_history_observation_source.py']+[row['path'] for row in p['test_scope']['old']]
assert len(production)==6 and len(tests)==3
review=here/'funding-knowledge-facts9-design-root-review-v1.json'; assert not review.exists()
review.write_text(json.dumps({'status':'ROOT_CLOSED_REVISED_FACTS9_DESIGN_ONLY','contract_sha256':sha(contract),'independent_peer_sha256':sha(peer),'source_support_test20_and_AST33_exact':True,'full_native_owner_contract_accepted':False,'KCF01':'Original HTTPX send-on and STDLIB worker dispatch still dereference overridable _collect after await/work. Collect-only changes and type/namespace identity do not establish original execution lineage.','chosen_unblocked_slice':'Six production supplied-facts paths plus two new tests and one explicit public-surface update; no admin path or native qualification.','root_extra_binding_oracle':'Snapshot the private HTTP response/body association before interpretation side effects; hash the exact body consumed by original accepted interpretation, not a later mutable response field. Preserve status/budget precedence and one GET.','runtime_or_actual_adoption':False},indent=2)+'\n',encoding='utf-8')
grant=here/'funding-knowledge-facts9-cache-root-grant-v1.json'; assert not grant.exists()
value={'status':'ROOT_GRANT_CACHE9_SOURCE_STATIC_ONLY_UNQUALIFIED_FUNDING_FACTS','same_owner':'win-naji/Codex01a16039 SAME R11 continuation; worker author, different peer later','contract_sha256':sha(contract),'root_design_review_sha256':sha(review),'independent_design_peer_sha256':sha(peer),'candidate_directory':'coin-m-funding-knowledge-foundation-v1','exact6_production':production,'exact3_tests':tests,'scope':'Only optional local body-availability metadata, original collectors freeze bytes once and reuse one original end-clock reading for elapsed and metadata, private accepted-decoded/bodySHA/timing carrier, additive unsigned one-GET observed path and factual immutable historical Observation. Preserve all legacy helpers/get/history methods and limits.','qualification':'K_body and K_page are supplied UNQUALIFIED facts. Numeric order does not establish shared clock coordinates, native collector execution, chronology/UTC/currentness, source-family/rootCAS/risk authority. No admin entry, binding or native-owned capture claim in this slice.','compatibility':['Original domain helpers/Request/Row/Page and all existing guards including VEN-1 remain wholeAST exact.','Original ReadClient get/request/admit/send/interpret and MarketClient old get/whole/history/risk lifecycle remain wholeAST exact after removing new methods/imports. Reuse original helpers once, no parser or budget clones.','Transport changes only original collect bodies and optional response field/strict native metadata validation; all timeout/cap/head/length/cancel/close/fault behavior retained. Retain optional HTTPX fallback.','Old test only exact new public method surface entry; all other old assertions/decorators/params exact. If another old path must change, stop for root scope expansion.','Old response safe repr exact. Review original serialization/model surfaces; avoid gratuitous legacy shape/behavior changes.'],'extra_same_body_binding':'The private observed path must detach response fields/body before _interpret side effects and hash the same immutable bytes interpreted; a recording budget hook that changes the donated original response.body must not mismatch parsed data and body SHA. No HttpRequest/target/query/headers/rawbody in retained carrier or observation/repr/error. A transient private response copy is permitted if it uses original native field semantics and preserves error/status/budget precedence.','required_tests':['Original real loopback native collector mechanics for each backend, plus explicit fake-clock mechanics separately labelled.','One original clock end read after bounded bytes; K_page after full parse; no UTC access/fallback/second GET/extra budget charge.','Missing metadata after original 418/429/status/headers effects, foreign/bool/reversed fields/digest fixed failures.','Interleaved request/body/page association, exact original raw-body SHA vs reserialized JSON, mutation at interpretation boundary.','Legacy unknown None/default/repr/surface and all original request/parser/venue/limits semantics conserved.'],'allowed_now':'CACHE source, AST, pinned original dependency closure and locked Ruff/format/strict/HYG/scope only. No product import, pytest collection or functional runs until root plus different peer source/static reviews and separate runtime release.','forbidden_actual_edits':['actual source980','HANDOFF','SAME2','HEAD/origin/sync','admin native bindings','source families/quality/CAS','B2/current/prediction/UTC/financial limits','router/accounts/models/mail/deploy'],'next':'Prepare immutable cache9 candidate, preserve raw/static epochs and whole-AST inverse. Actual adoption needs later published exact claim after whole2 closes.'}
grant.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'root_review_sha256':sha(review),'grant':str(grant),'grant_sha256':sha(grant),'candidate_paths':9}))
