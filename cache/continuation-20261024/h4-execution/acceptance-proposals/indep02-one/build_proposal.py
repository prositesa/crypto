"""Offline first990->potential991 candidate only. No ledger/test/source execution."""
from pathlib import Path
import hashlib
import json

BASE=Path('C:/Users/NSDAA/CRYPTO')
H4=BASE/'.cache/continuation-20261024/h4-execution'
HERE=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
peer_path=H4/'packs/indep02-native-mapping-v2/mv14-runtime-review.json'
assert sha(peer_path)=='f10ae5b07ce8f7cd715e88f0507be09d115499230cf1e8b96f3f090fc731ebd4'
peer=read(peer_path)
parent_path=H4/'acceptance/first990.json'
assert sha(parent_path)=='99f96a70967f314442c54d288b446ecda7ca45dc68f6a850f2c5d08e7cbef4f4'
parent=read(parent_path)
catalogue=read(H4/'packs/indep02-native-mapping-v2/catalogue.json')
fault=catalogue['mutations'][0]
native=read(H4/'runs/INDEP02-NATIVE-MAPPING-V2/results.json')['results'][0]
def key(row):
    targets=row.get('targets') or [{'path':row['path'],'mutant_sha256':row['mutant_sha256']}]
    return tuple(sorted((t['path'].replace(chr(92),'/'),t['mutant_sha256']) for t in targets))
targets=[{'path':t['path'],'base_sha256':t['base_sha256'],'mutant_sha256':t['candidate_mutant_sha256']} for t in fault['targets']]
assert len(parent['kill_table'])==parent['total_accepted']==990
seen={key(row) for row in parent['kill_table']}
assert len(seen)==990 and key({'targets':targets}) not in seen
pinned=dict(peer['pinned_inputs'])
for p in [peer_path,H4/'packs/indep02-native-mapping-v2/mv14_audit.py',H4/'packs/indep02-native-mapping-v2/catalogue.json']:
    pinned[p.relative_to(BASE).as_posix()]=sha(p)
assert all(sha(BASE/p)==digest for p,digest in pinned.items())
row={'id':native['id'],'origin':fault['origin'],'description':fault['description'],'targets':targets,
     'complete_payload_sha256':native['complete_payload_sha256'],'primary_nodes':native['primary_nodes'],
     'raw_status':native['status'],'native_log':str(H4/'runs/INDEP02-NATIVE-MAPPING-V2'/native['log']),
     'native_log_sha256':sha(H4/'runs/INDEP02-NATIVE-MAPPING-V2'/native['log']),
     'peer_review_sha256':sha(peer_path),'actual_failure_signatures':native['proof']['failures'],
     'scope_limit':'Actual native evaluate emitted ApprovedOrderIntent quantity15; unchanged SI1 FakeGuard returned categorical GUARD.RISK_PER_TRADE at original primary guardPASS assertion320. Complete HUMAN operand omission in evaluator+entry verifier only; no core financial oracle donated.',
     'same_complete_payload_as':None,'own20_extra':0}
proposal={'schema':'h4-indep02-one-acceptance-proposal-v1','status':'PROPOSAL_ONLY_ROOT_REVIEW_REQUIRED',
 'parent':parent_path.relative_to(BASE).as_posix(),'parent_sha256':sha(parent_path),'parent_accepted_unique':990,
 'candidate_new_unique_payloads':1,'candidate_total_if_root_accepts':991,'row':row,
 'source_head':peer['source_head'],'bundle_sha256':peer['bundle_sha256'],'source_files':1275,
 'actual_phases':{'fresh_baseline_passed':1,'mutated_actual_call_assertion':1,'fresh_restored_passed':1,
                  'raw_status':'KILLED_CANDIDATE','two_target_imports_before_after':True,'protected_oracle_modules':15,
                  'source_private_fully_restored':True},
 'original_obligation':'P4 AMENDMENT8 PLAN1749 INDEP-02',
 'bounded_closure_proposed':'Native entry HUMAN ceiling omission is caught by the frozen independent FakeGuard on350995e3. Later KR12 changes to participating modules require scoped AST/runtime impact review before final integration acceptance.',
 'original_unrelated_trial':peer['original_unrelated_trial'],'dedup_complete_target_payloads':{'parent_unique':990,'duplicates':0,'candidate_additions':1},
 'pinned_inputs':pinned,'acceptance_applied':False,'own20_extra':0,'H4_full_acceptance':False,'phase_acceptance':False,
 'remaining_after_candidate':'KR12 prerequisite14/current integration, final guard/kernel gate, remaining H4/V/ARM/thorough/scope/public exit; no fullPhase4 closure inferred.'}
out=HERE/'acceptance-proposal.json'
out.write_text(json.dumps(proposal,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'parent990':sha(parent_path),'potential_total':991,'applied':False,'sealed_inputs':len(pinned)}))
