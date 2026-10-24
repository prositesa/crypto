from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
old=root/'acceptance/first356.json'
assert sha(old.read_bytes())=='5ce7c647057846c564ad1545e9cc09118640a6b0609d75f8a9698c73ff29343b'
record=json.loads(old.read_bytes())
peer=root/'packs/r11-57-cef/handoff-runtime-review.json'
assert sha(peer.read_bytes())=='c399c1acdbbdbbe3db2c452362ed005846572537e3a0bb937691889605838942'
observed=root/'packs/r11-reviewed/holds-resolution-v1/observed-c2-semantic-calls.json'
assert sha(observed.read_bytes())=='71087c1b476fba5557bb4b748542f861e8db7e0a31c8fa93cc338c04912930a1'
contracts=json.loads(observed.read_bytes())
native=json.loads((root/'runs/R11-57-CEF/results.json').read_bytes())
assert native['source_unchanged'] and native['private_fully_restored'] and native['completed_selected_rows']
decisions=[]
ids={'H4-R11-C2-M11','H4-R11-C2-M13','H4-R11-C2-M18'}
for r in native['results']:
    if r['id'] not in ids:continue
    assert r['status']=='INFRA' and r['exit']==1 and r['byte_exact_restored'] and r['whole_private_inventory_restored']
    assert r['junit']=={'missing':False,'cases':1,'failures':1,'errors':0,'skipped':0}
    assert r['gate']['outcomes']=={'failed':1} and not r['proof']['integrity_errors']
    assert len(r['proof']['failures'])==1
    f=r['proof']['failures'][0]
    assert f['when']=='call' and f['exception_type']=='InvalidCommit' and not f['actual_assertion']
    assert f['nodeid'] in r['primary_nodes']
    assert all(t in f['longrepr'] for t in ['trader.risk.memory_store.InvalidCommit: invalid original H1 ledger','trader_domain.risk_reservations.ReservationInputError: accepted event has no matching prior dispatch'])
    baseline=native['baselines'][r['baseline']]
    assert baseline['status']=='BASELINE_PASS' and baseline['exit']==0
    assert baseline['proof']['collected_nodeids']==r['proof']['collected_nodeids']
    assert baseline['proof']['profile']==r['proof']['profile'] and baseline['proof']['effective_test_settings']==r['proof']['effective_test_settings']
    known=next(c for c in contracts['per_row_review'] if c['id']==r['id'])
    assert known['same_collection'] and known['restored'] and not known['integrity_errors']
    decision={'id':r['id'],'path':r['path'],'base_sha256':r['base_sha256'],'mutant_sha256':r['mutant_sha256'],'primary_nodes':r['primary_nodes'],
       'status':'ACCEPTED_BOUNDED_SEMANTIC_CALL_H4_KILL','raw_status_preserved':'INFRA','raw_actual_assertion':False,
       'native_log':str(root/'runs/R11-57-CEF'/r['log']),'peer_review_sha256':sha(peer.read_bytes()),
       'expected_exception_contract':{'qualified_type':contracts['exception_class'],'message':contracts['message_exact'],'cause_qualified_type':contracts['chained_cause_class'],'cause_message':contracts['chained_cause_message_exact'],'when':'call','named_nodes':r['primary_nodes']},
       'valid_original_fixture_and_actual_fault':known['independent_manual_cause'],
       'scope_limit':'Only this exact complete-target mutation and original designated test. Valid repository commit/dispatch and initial snapshot succeed; the original test deliberately mutates caller/returned graph, then a snapshot of the repository raises the exact integrity failure because detachment was removed. This violates the promised unchanged owned ledger. No import/setup/collection fault or arbitrary InvalidCommit is accepted. Equality operand raises; no completed assertion or exact sequential loop iteration is invented.'}
    decisions.append(decision)
assert {r['id'] for r in decisions}==ids
review={'status':'ROOT_APPROVED_THREE_EXACT_SEMANTIC_CALL_CONTRACTS','plan_authority':'p4-design/PLAN.md339-347 requires actual named failing test and exact restore, not only AssertionError. Cached strict classifier remains unchanged. This is manual qualification of three already recorded and independently diagnosed semantic regressions, not a blanket rule accepting exception names.',
    'parent_snapshot_sha256':sha(old.read_bytes()),'independent_native_cause_review_sha256':sha(peer.read_bytes()),'observed_contracts_sha256':sha(observed.read_bytes()),'decisions':decisions,
    'reruns':0,'source_test_driver_or_profile_changes':0,'raw_outputs_changed':False,'extra_H4_own20_credit':0,'H4_full_acceptance':False,'phase_acceptance':False}
out=root/'packs/r11-57-cef/root-semantic-call-approval.json'
assert not out.exists()
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
record['kill_table'].extend(decisions)
assert len(record['kill_table'])==len({r['id'] for r in record['kill_table']})==359
assert len({(r['path'],r['mutant_sha256']) for r in record['kill_table']})==359
record.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST359',total_accepted=359,unique_complete_target_edits=359,parent_receipt_sha256=sha(old.read_bytes()))
record['manual_semantic_contract_qualifications']={'approval_sha256':sha(out.read_bytes()),'rows':sorted(ids),'strict_assertion_candidates':356,'bounded_semantic_call_kills':3,'raw_INFRA_history_unchanged':True,'no_driver_exception_policy_widening':True}
new=root/'acceptance/first359.json'
assert not new.exists()
new.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'accepted':359,'receipt_sha256':sha(new.read_bytes()),'semantic_approval_sha256':sha(out.read_bytes()),'repeated_executions':0,'phase_acceptance':False}),flush=True)
