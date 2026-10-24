from pathlib import Path
import hashlib
import json
h4=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution');sha=lambda b:hashlib.sha256(b).hexdigest()
parent=h4/'acceptance/first753.json';assert sha(parent.read_bytes())=='aec46a30c4415ea11060ddeb292a42ee55b6663f5304879711f240e696f70dc5'
record=json.loads(parent.read_bytes())
peer=h4/'packs/r0-r8-205-all-cef/handoff-runtime-review.json';assert sha(peer.read_bytes())=='8cb81bf255112f33e1e570b46f0b53ac031e7e59c074ee3d2e8ba9cd013e41f3'
review=json.loads(peer.read_bytes());assert not review['issues'] and not review['pending_ids']
manual={r['id']:r for r in review['non_strict_per_row_cause_proposal']};assert len(manual)==18
run=h4/'runs/R0-R8-205-ALL-CEF';d=json.loads((run/'results.json').read_bytes())
launcher=json.loads((h4/'launchers/R0-R8-205-ALL-CEF-result.json').read_bytes())
assert launcher['exit']==3 and d['summary']=={'INFRA':18,'KILLED_CANDIDATE':187}
assert d['completed_selected_rows'] and d['source_unchanged'] and d['private_fully_restored'] and len(d['results'])==205
assert all(b['status']=='BASELINE_PASS' for b in d['baselines'].values())
approval={'schema':'h4-root-exact-r0-eighteen-qualification-v1','peer_sha256':sha(peer.read_bytes()),'root_review':'Root read all18 exact valid-fixture causal summaries and native classes/edited frames, plus both value-dependent parameter-ID diffs and actual c1/c2 trace evidence. All original named tests detect exact scoped faults in CALL phase with valid original GREEN settings/source. Two dynamic-ID changes are exactly induced enum value spellings, same test function/count/allotherIDs, with real c1 and fixed c2 assertions; no missing selector or broad collection waiver. Numeric Hypothesis groups are bound to exact printed native AssertionError children plus literal golden failures. Other constructor/parser/config/cardinality/zero-denominator/refusal contracts retain actual raw exceptions. RawINFRA and actualassertionfalse preserved, no generic exception registry, test rewrite or invented completed later assertion.','rows':{},'phase_acceptance':False}
def key(r):
    ts=r['targets'] if 'targets' in r else [{'path':r['path'],'mutant_sha256':r['mutant_sha256']}]
    return tuple(sorted((t['path'],t['mutant_sha256']) for t in ts))
added=duplicates=0
for r in d['results']:
    assert r['byte_exact_restored'] and r['whole_private_inventory_restored']
    fs=r['proof']['failures'];assert fs and all(f['when']=='call' for f in fs)
    if r['status']=='KILLED_CANDIDATE':
        assert all(f['actual_assertion'] for f in fs)
        kind='STRICT_ACTUAL_NAMED_ASSERTION';scope='Original task complete payload and actual named assertion/pytestraises failure; source-sensitive text targets have actual native AR-P04/BROKEN or RSK1 scanner signal, not compile/import error. Independent frozen review pins causes/source/origins and full restoration.'
    else:
        q=manual[r['id']];assert q['zero_setup_collection_XML_errors'] and q['no_driver_policy_or_original_test_change']
        if not q['same_collection']:
            assert r['id'] in {'R2.R2-M2','R2.R2-M2b'}
            a=q['collection_difference']['baseline_only'];b=q['collection_difference']['mutant_only'];assert len(a)==len(b)==1 and a[0].split('[')[0]==b[0].split('[')[0]
            assert len(r['proof']['collected_nodeids'])==len(d['baselines'][r['baseline']]['proof']['collected_nodeids'])
        kind=q['proposed_review_kind'];scope=q['independent_actual_cause']
        approval['rows'][r['id']]={'path':r['path'],'base_sha256':r['base_sha256'],'mutant_sha256':r['mutant_sha256'],'primary_nodes':r['primary_nodes'],'kind':kind,'reason':scope,'collection_difference':q['collection_difference'],'actual_failure_signatures':[(f['nodeid'],f['exception_type'],sha(f['message'].encode()),sha(f['longrepr'].encode()),f['actual_assertion']) for f in fs],'raw_status':'INFRA'}
    entry={'id':r['id'],'path':r['path'],'base_sha256':r['base_sha256'],'mutant_sha256':r['mutant_sha256'],'primary_nodes':r['primary_nodes'],'status':'ACCEPTED_CAUSAL_H4_KILL','qualification_kind':kind,'raw_status':r['status'],'native_log':str(run/r['log']),'peer_review_sha256':sha(peer.read_bytes()),'scope_limit':scope}
    prior=next((x for x in record['kill_table'] if key(x)==key(entry)),None)
    if prior:
        entry.update(same_complete_payload_as=prior['id'],extra_unique_credit=0);record['additional_original_witnesses'].append(entry);duplicates+=1
    else:record['kill_table'].append(entry);added+=1
assert len(approval['rows'])==18
p=h4/'acceptance/root-exact-r0-eighteen-qualification.json';assert not p.exists();p.write_text(json.dumps(approval,indent=2)+'\n',encoding='utf-8')
count=len(record['kill_table']);assert count==len({key(r) for r in record['kill_table']})
record['packs'].append({'label':'R0-R8-205-ALL-CEF','original_obligations':206,'actual_physical_trials':205,'accepted_new_unique':added,'additional_original_witnesses':duplicates,'canonical_json_two_originals_four_actual_named_failures_zero_alias_extra':True,'reused_GREEN_baselines_not_fresh':33,'fresh_GREEN_baselines':137,'review_sha256':sha(peer.read_bytes()),'manual_eighteen_sha256':sha(p.read_bytes()),'source_head':d['source_head'],'launcher_log_sha256':launcher['log_sha256']})
record.update(status=f'ROOT_ACCEPTED_BOUNDED_H4_FIRST{count}',total_accepted=count,unique_complete_target_edits=count,parent_receipt_sha256=sha(parent.read_bytes()))
record['remaining']='Phase4 full scope overlay now1031 originals; MV0/MV1 amended13 incl4create spellings, KR0 retained20 and KR12 prerequisite14 need exact bounded current execution/supersession disposition; original guard dependency repairs/current independence and finalH4/V/ARM/thorough/scope/publicexits remain. No whole phase acceptance.'
p=h4/f'acceptance/first{count}.json';assert not p.exists();p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'accepted_unique':count,'R0_new_unique':added,'R0_original_new_witnesses_zero_extra':duplicates,'receipt_sha256':sha(p.read_bytes()),'manual18_sha256':sha((h4/'acceptance/root-exact-r0-eighteen-qualification.json').read_bytes()),'phase_acceptance':False}),flush=True)
