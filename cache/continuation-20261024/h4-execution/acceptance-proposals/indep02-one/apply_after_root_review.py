"""ROOT ONLY offline acceptance after explicit actual-cause review. No tests/source changes."""
from pathlib import Path
import copy
import hashlib
import json
import sys

BASE=Path('C:/Users/NSDAA/CRYPTO')
H4=BASE/'.cache/continuation-20261024/h4-execution'
HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
def key(row):
    targets=row.get('targets') or [{'path':row['path'],'mutant_sha256':row['mutant_sha256']}]
    return tuple(sorted((t['path'].replace(chr(92),'/'),t['mutant_sha256']) for t in targets))
assert len(sys.argv)==2,'Pass separately authored root qualification after review.'
proposal_path=HERE/'acceptance-proposal.json'
proposal=read(proposal_path)
approval_path=Path(sys.argv[1]).resolve()
assert approval_path.is_relative_to(BASE)
approval=read(approval_path)
assert approval['schema']=='h4-root-indep02-one-qualification-v1' and approval['reviewer']=='root'
assert approval['proposal_sha256']==sha(proposal_path)
assert approval['reviewed_actual_native_approval_guard_G6_two_imports_oracles_restore'] is True
assert approval['approved_payload_id']==proposal['row']['id']
assert approval['preserve_original_unrelated_zero_credit'] is True and approval['phase_acceptance'] is False
for relative,digest in proposal['pinned_inputs'].items():
    assert sha(BASE/relative)==digest,relative
parent_path=BASE/proposal['parent']
assert sha(parent_path)==proposal['parent_sha256']
record=copy.deepcopy(read(parent_path))
assert len(record['kill_table'])==record['total_accepted']==990
seen={key(row) for row in record['kill_table']}
candidate=proposal['row']
assert len(seen)==990 and key(candidate) not in seen and candidate['same_complete_payload_as'] is None
row={k:v for k,v in candidate.items() if k not in {'same_complete_payload_as','own20_extra'}}
row.update(status='ACCEPTED_CAUSAL_H4_KILL',qualification_kind='STRICT_ACTUAL_NATIVE_FAKEGUARD_G6_ASSERTION',root_qualification_sha256=sha(approval_path))
record['kill_table'].append(row)
assert len(record['kill_table'])==991 and len({key(r) for r in record['kill_table']})==991
record['packs'].append({'label':'INDEP02-NATIVE-MAPPING-V2','source_head':proposal['source_head'],'actual_physical_trials':1,
 'original_obligations':1,'accepted_new_unique':1,'own20_extra':0,'raw_statuses':{'KILLED_CANDIDATE':1},
 'proposal_sha256':sha(proposal_path),'peer_review_sha256':candidate['peer_review_sha256'],'root_qualification_sha256':sha(approval_path)})
record.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST991',total_accepted=991,unique_complete_target_edits=991,
 parent_receipt_sha256=sha(parent_path),H4_full_acceptance=False,phase_acceptance=False,remaining=proposal['remaining_after_candidate'])
record['INDEP02_resolution']={'proposal_sha256':sha(proposal_path),'root_qualification_sha256':sha(approval_path),
 'bounded_proof':proposal['bounded_closure_proposed'],'original_unrelated_trial':proposal['original_unrelated_trial'],'own20_extra':0}
out=H4/'acceptance/first991.json'
assert not out.exists()
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
assert sha(parent_path)==proposal['parent_sha256']
print(json.dumps({'status':record['status'],'sha256':sha(out),'added_unique':1,'accepted_total':991,'phase_acceptance':False}))
