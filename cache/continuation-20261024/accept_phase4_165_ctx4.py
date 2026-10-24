from pathlib import Path
import hashlib
import json
h4=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
parent=h4/'acceptance/first583.json'
assert sha(parent.read_bytes())=='904ea9a74f630c3c085bba02324760dcc3c66e12c391710debcacbdab597a177'
record=json.loads(parent.read_bytes())
specs=[('R11-165-SCRATCH','packs/r11-165-scratch/mv14-runtime-review.json','11ba41e75b0b31dbec34bab58fe61caa5ed6a28cba731f7f465ebd39eda14673'),('KR1-CTX4-CEF','packs/kr1-ctx4-proposal/kr4-runtime-review.json','9fd737244bfae8a5b3951c49d0683eeda09cbe4ba94cdba89661d0085913d6c9')]
manual={
'H4-R11-RV-M03':'Removing exact venue association filtering admits foreign operating and activation rows: two original DID NOT RAISE CollectorUnavailable assertions1298 actually fail. Foreign authorization reaches native RiskInputs and raises ValidationError1315 with exact signing-algorithm venue invariant, instead of CollectorUnavailable. Root read complete actual three traces; qualifies exact mixed venue-boundary row, no general ValidationError rule.',
'H4-KR1-second-CTX-1':'Valid short funding/cap original test280 reaches native FundingCaps.lower1071. Replacing exact copy_negate with unary negation raises decimal.Inexact under the ORIGINAL precision2/trap context. First original adverse rate check succeeds. Exact numerical context-independence contract, no completed second equality claimed.',
'H4-KR1-second-CTX-2':'Original valid adverse short rate at test279 enters native adverse_hourly_rate1121. Replacing Fraction multiplication with ambient Decimal multiplication raises decimal.Inexact at sign*rate. Original precise literal comparison operand raises, not a completed assertion.',
'H4-KR1-second-CTX-3':'After original first two precise rate comparisons succeed, native venue_position_cap1417 now multiplies Decimal open-interest share and size in ambient precision2 and raises decimal.Inexact at the deliberately mutated operation; valid original financial inputs and step bound retained. No returned quantity asserted past call failure.',
'H4-KR1-second-CTX-4':'Original valid fee-cap/ceiling fixture enters native ceiling_issues165. Replacing Fraction ceiling*bps with ambient Decimal multiplication raises decimal.Inexact under original precision2/trap instead of returning the single contradiction. Exact original numerical context-independence contract; len/equality not completed.'}
approval={'schema':'h4-root-exact-five-semantic-qualification-v1','root_review':'Root read original current functions/inputs/context and complete actual5 native trace sets. Exact per-row scoped fault, original named CALL, class/message/trace and restored baseline bound below; no blanket exception acceptance, rerun, test rewriting or raw status change. H4 requires original named detection, not necessarily completed AssertionError.','rows':{},'phase_acceptance':False}
for label,peerpath,pin in specs:
    peer=h4/peerpath;assert sha(peer.read_bytes())==pin
    run=h4/'runs'/label;d=json.loads((run/'results.json').read_bytes())
    launcher=json.loads((h4/'launchers'/f'{label}-result.json').read_bytes())
    assert launcher['exit']==3 and d['completed_selected_rows'] and d['source_unchanged'] and d['private_fully_restored']
    assert all(b['status']=='BASELINE_PASS' for b in d['baselines'].values())
    added=duplicates=0
    for row in d['results']:
        assert row['byte_exact_restored'] and row['whole_private_inventory_restored']
        failures=row['proof']['failures'];assert failures and all(f['when']=='call' for f in failures)
        if row['status']=='KILLED_CANDIDATE':
            assert all(f['actual_assertion'] for f in failures)
            kind='STRICT_ACTUAL_ASSERTION';scope='Actual original named assertion/DIDNOTRAISE calls independently verified; same original complete fault and valid source, no safe CALC_FAILURE relabeled unsafe approval.'
        else:
            assert row['status']=='INFRA' and row['id'] in manual
            kind='EXACT_MIXED_OR_SEMANTIC_CALL_CONTRACT';scope=manual[row['id']]
            actual=[(f['nodeid'],f['exception_type'],f['message'],sha(f['longrepr'].encode())) for f in failures]
            approval['rows'][row['id']]={'label':label,'path':row['path'],'base_sha256':row['base_sha256'],'mutant_sha256':row['mutant_sha256'],'primary_nodes':row['primary_nodes'],'reason':scope,'exact_actual_failures':actual,'peer_sha256':pin,'raw_status':'INFRA'}
        entry={'id':row['id'],'path':row['path'],'base_sha256':row['base_sha256'],'mutant_sha256':row['mutant_sha256'],'primary_nodes':row['primary_nodes'],'status':'ACCEPTED_CAUSAL_H4_KILL','qualification_kind':kind,'raw_status':row['status'],'native_log':str(run/row['log']),'peer_review_sha256':pin,'scope_limit':scope}
        prior=next((r for r in record['kill_table'] if (r['path'],r['mutant_sha256'])==(row['path'],row['mutant_sha256'])),None)
        if prior:
            entry.update(same_complete_payload_as=prior['id'],extra_unique_credit=0);record['additional_original_witnesses'].append(entry);duplicates+=1
        else:record['kill_table'].append(entry);added+=1
    record['packs'].append({'label':label,'accepted_new_unique':added,'additional_original_witnesses':duplicates,'source_head':d['source_head'],'review_sha256':pin,'launcher_log_sha256':launcher['log_sha256']})
assert len(approval['rows'])==5
p=h4/'acceptance/root-exact-five-165-ctx4-qualification.json';assert not p.exists()
p.write_text(json.dumps(approval,indent=2)+'\n',encoding='utf-8')
count=len(record['kill_table']);assert count==len({(r['path'],r['mutant_sha256']) for r in record['kill_table']})
record.update(status=f'ROOT_ACCEPTED_BOUNDED_H4_FIRST{count}',total_accepted=count,unique_complete_target_edits=count,parent_receipt_sha256=sha(parent.read_bytes()),manual_five_receipt_sha256=sha(p.read_bytes()))
record['remaining']='NativeR0-R8-205/composite8 raw acceptance, explicit MV0/MV1 current H4 thirteen original obligations and lead full scope reconciliation, authoritative H4gate and finalV/ARM/thorough/scope/SI1/publicfact/user exits remain.'
p=h4/f'acceptance/first{count}.json';assert not p.exists()
p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'accepted_unique':count,'zero_extra_witnesses_total':len(record['additional_original_witnesses']),'receipt_sha256':sha(p.read_bytes()),'phase_acceptance':False}),flush=True)
