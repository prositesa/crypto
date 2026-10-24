from pathlib import Path
import hashlib
import json
h4=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
parent=h4/'acceptance/first361.json'
assert sha(parent.read_bytes())=='82139ae0d6d45e9c3e705bc6e7507f8551ccb99ea2eb5da916016972d9aff51a'
record=json.loads(parent.read_bytes())
record.setdefault('additional_original_witnesses',[])
specs=[('R11-SINGLES-11-CEF','packs/r11-singles-11-cef/mv14-runtime-review.json','db951f9cc5854a168c468da769aa200bc53ba546f39281cf6125a85848099382'),('R11-SEMANTIC-42-OBSERVATION','packs/r11-semantic-42-observation/kr4-runtime-review.json','e40602f2ecceb018013263b8ef9063cb0fb8e72792c2db1dac9c350eb50df71e'),('R11-V5-170-CEF','packs/r11-v5-170-cef/handoff-runtime-review.json','a5c56b4bc4c5b12809cb7fb422d88d319ea3cbccce723b856aaedead29f2d247')]
manual={}
peer42=json.loads((h4/specs[1][1]).read_bytes())
assert not peer42['issues'] and len(peer42['rows'])==42
for row in peer42['rows']:
    if row['raw_status_unchanged']=='INFRA':
        assert row['manual_semantic_qualification_proposed'] and row['restoration_verified']
        assert row['baseline_was_GREEN_and_identical_collection']
        manual[row['id']]={'reason':row['independent_valid_fixture_causal_review'],'kind':row['native_classification'],'failures':[(f['nodeid'],f['exception_type'],f['message'],f['longrepr_sha256']) for f in row['actual_failures']]}
manual['H4-R11-H5A-M5']={'reason':'Original LAB_ASSUMED_ARMED/PAPER verifier returns True after adding PAPER to lab books; actual original behavior assertion1641 fails. Independent structural list.index ValueError1738 is separate, same removed required source condition. Root qualifies exact mixed row on actual behavioral assertion and causal source lookup, not ValueError class in general.','kind':'MIXED_NATIVE_ASSERTION_AND_STRUCTURAL_LOOKUP'}
manual['H4-R11-P415-STORE-INLOCK-CAS']={'reason':'The original competitor commit succeeds between off-lock validation and publication. Removing in-lock root identity fence reaches old-head audit tap and leaks AuditTapRefused at1906 instead of returning Stale. Qualifies exact stale-result/availability contract. Audit tap prevents stale overwrite; neither completed Stale assertion nor competitor overwrite is claimed.','kind':'NATIVE_STALE_RESULT_CONTRACT_AUDIT_TAP_REFUSAL'}
approval={'schema':'h4-root-exact-row-manual-qualification-v1','root_review':'Root read all42 independent per-row valid-fixture causes and actual exception/message/trace identities, mixed structural/native cases, both original deterministic lock timeouts, constructor/typed-refusal/cardinality boundaries, and actual V5+H5A raw failure traces. Original named tests must fail for their own exact complete fault; assertions need not complete when a real API operand raises. No compile/import/collection/setup failure qualifies. Raw statuses unchanged; manual decisions apply only to listed exact source/payload/primary/class/message/trace, never a reusable exception-class policy.','rows':{},'phase_acceptance':False}
for label,peerpath,pin in specs:
    peer=h4/peerpath
    assert sha(peer.read_bytes())==pin
    run=h4/'runs'/label
    native=json.loads((run/'results.json').read_bytes())
    launcher=json.loads((h4/'launchers'/f'{label}-result.json').read_bytes())
    assert launcher['exit'] in (0,3)
    assert native['completed_selected_rows'] and native['source_unchanged'] and native['private_fully_restored']
    assert all(b['status']=='BASELINE_PASS' for b in native['baselines'].values())
    added=0
    duplicates=0
    for r in native['results']:
        assert r['byte_exact_restored'] and r['whole_private_inventory_restored']
        failures=r['proof']['failures']
        assert failures and all(f['when']=='call' for f in failures)
        if r['status']=='KILLED_CANDIDATE':
            assert all(f['actual_assertion'] for f in failures)
            kind='STRICT_ACTUAL_ASSERTION'
            scope='Exact complete payload with actual original named assertion failures; immutable independent raw-cause review retained.'
        else:
            assert r['status']=='INFRA' and r['id'] in manual
            q=manual[r['id']]
            kind=q['kind'];scope=q['reason']
            actual=[(f['nodeid'],f['exception_type'],f['message'],sha(f['longrepr'].encode())) for f in failures]
            if 'failures' in q:assert actual==q['failures']
            approval['rows'][r['id']]={'label':label,'path':r['path'],'base_sha256':r['base_sha256'],'mutant_sha256':r['mutant_sha256'],'primary_nodes':r['primary_nodes'],'kind':kind,'reason':scope,'exact_actual_failures':actual,'peer_sha256':pin,'raw_status':'INFRA'}
        entry={'id':r['id'],'path':r['path'],'base_sha256':r['base_sha256'],'mutant_sha256':r['mutant_sha256'],'primary_nodes':r['primary_nodes'],'status':'ACCEPTED_CAUSAL_H4_KILL','qualification_kind':kind,'raw_status':r['status'],'native_log':str(run/r['log']),'peer_review_sha256':pin,'scope_limit':scope}
        prior=next((x for x in record['kill_table'] if (x['path'],x['mutant_sha256'])==(r['path'],r['mutant_sha256'])),None)
        if prior:
            entry['same_complete_payload_as']=prior['id'];entry['extra_unique_credit']=0
            record['additional_original_witnesses'].append(entry);duplicates+=1
        else:record['kill_table'].append(entry);added+=1
    record['packs'].append({'label':label,'accepted_new_unique':added,'additional_original_witnesses':duplicates,'source_head':native['source_head'],'review_sha256':pin,'launcher_log_sha256':launcher['log_sha256']})
assert len(approval['rows'])==43
outapproval=h4/'acceptance/root-exact-43-manual-qualification.json'
assert not outapproval.exists()
outapproval.write_text(json.dumps(approval,indent=2)+'\n',encoding='utf-8')
count=len(record['kill_table'])
assert count==len({(r['path'],r['mutant_sha256']) for r in record['kill_table']})
record.update(status=f'ROOT_ACCEPTED_BOUNDED_H4_FIRST{count}',total_accepted=count,unique_complete_target_edits=count,parent_receipt_sha256=sha(parent.read_bytes()),manual_43_receipt_sha256=sha(outapproval.read_bytes()))
record['remaining']='R11-165/R0-R8-205/composite8 and KR1CTX4 actual trials/reviews, complete original-obligation deduplication/equivalence reconciliation, authoritative H4gate and finalV/ARM/thorough/scope/exit handoffs remain. No phase acceptance from bounded kills.'
out=h4/f'acceptance/first{count}.json'
assert not out.exists()
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'accepted_unique':count,'zero_extra_new_witnesses':len(record['additional_original_witnesses']),'manual43_sha256':sha(outapproval.read_bytes()),'receipt':str(out),'receipt_sha256':sha(out.read_bytes()),'phase_acceptance':False}),flush=True)
