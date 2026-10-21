"""Precise test-only inverse AST; no candidate imports or test execution."""
import ast
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE=Path(__file__).resolve().parent
OUT=HERE/'guard-v15-fixture-delta-peer-01a16039.json'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
oldpath=HERE/'candidate-bundle-v14-pinned.json'
newpath=HERE/'candidate-bundle-v15-pinned.json'
assert sha(oldpath)=='ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300'
assert sha(newpath)=='948ce5a61c111437ce9281b29567fe28ca759ba0bf09e7b390919c2a2a5945ae'
old,new=json.loads(oldpath.read_bytes()),json.loads(newpath.read_bytes())
same=[]
for name,row in new['paths'].items():
    assert sha(Path(row['candidate']))==row['candidate_sha256']
    if not name.endswith('test_native_guard_policy_binding.py'):
        assert row['candidate_sha256']==old['paths'][name]['candidate_sha256'];same.append(name)
name='tests/unit/ctl/test_native_guard_policy_binding.py'
before=ast.parse(Path(old['paths'][name]['candidate']).read_bytes())
after=ast.parse(Path(new['paths'][name]['candidate']).read_bytes())
normalized=copy.deepcopy(after)
fn=next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name=='test_a_new_verified_positive_cannot_reuse_the_old_financial_anchor')
added="""before = repository._capture_root()
first = prior._publish_actual_reducing_audit(repository)
assert isinstance(first, Committed)
assert not first.duplicate
after = repository._capture_root()
assert after.head != before.head
assert after.books[RiskBook.PAPER].revision == before.books[RiskBook.PAPER].revision + 1
assert after.books[RiskBook.PAPER].states is before.books[RiskBook.PAPER].states
assert after.books[RiskBook.PAPER].ledger is before.books[RiskBook.PAPER].ledger
assert after.books[RiskBook.PAPER].cash_holds is before.books[RiskBook.PAPER].cash_holds
assert not first.receipt.ledger_after.items
assert first.receipt.cash is None
"""
nodes=ast.parse(added).body
matches=[i for i in range(len(fn.body)-len(nodes)+1) if all(dump(a)==dump(b) for a,b in zip(fn.body[i:i+len(nodes)],nodes,strict=True))]
assert len(matches)==1
replacement=ast.parse('first = repository.commit(_approved(runtime))\nassert isinstance(first, Committed)').body
index=matches[0];fn.body[index:index+len(nodes)]=replacement
assert dump(normalized)==dump(before)
asserts=lambda t:Counter(dump(n) for n in ast.walk(t) if isinstance(n,ast.Assert))
a,c=asserts(before),asserts(after);assert not a-c and sum(a.values())==89 and sum(c.values())==97
assert not OUT.exists()
result={'status':'SOURCE_REVIEW_AND_PRECISE_FIXTURE_ONLY_AST_CLEAR_RUNTIME_PENDING','bundle_sha256':sha(newpath),'test_sha256':new['paths'][name]['candidate_sha256'],'six_other_paths_raw_exact_v14':same,'whole_module_AST_exact_after_only_literal_first_commit_sequence_inverse':True,'old_assertions':89,'new_assertions':97,'all_old_assertion_multiplicities_retained':True,'changed_function':'test_a_new_verified_positive_cannot_reuse_the_old_financial_anchor','read_review':'Existing genuine reducing audit helper builds the real PAPER close unit, asserts no state updates/reservation, and commits it. New fixture asserts head/revision progress and exact state/ledger/cash-hold identity/no cash or reservations. Second native-derived/evaluated/independently-verified financial approval and guard refusal remain untouched. Successful first-positive closure/duplicate control and all other52 passed test IDs are unchanged. No product limit/source change.','preserved_red_peer':'guard-v14-terminal-red-peer-01a16039.json','preserved_red_peer_sha256':'b1cc41581cd5a11d666c1e191af96ee580ebb5805ff14b34dc3cd38295d3de71','runtime':'No tests, collection, static tools, product imports or vendor/router commands run by this audit.52 old passes remain v14 epoch until complementary final ID proof. Proposed159+52 union must be checked by exact IDs, not arithmetic alone.','adoption_clearance':False,'helper_sha256':sha(Path(__file__))}
OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'receipt':str(OUT),'sha256':sha(OUT),'runtime':False}))
