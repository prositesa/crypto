"""ROOT ONLY: offline append after explicit review of18 native causes; no test execution."""
from pathlib import Path
import copy
import hashlib
import json
import sys

BASE = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
H4 = BASE/'.cache/continuation-20261024/h4-execution'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())


def key(row):
    targets = row.get('targets') or [{'path':row['path'],'mutant_sha256':row['mutant_sha256']}]
    return tuple(sorted((t['path'].replace('\\','/'),t['mutant_sha256']) for t in targets))


assert len(sys.argv) == 2,'Pass separately authored root qualification JSON after reviewing proposal.'
proposal_path = HERE/'acceptance-proposal.json'
proposal = read(proposal_path)
assert sha(proposal_path) == read(HERE/'review.json')['proposal_sha256']
approval_path = Path(sys.argv[1]).resolve()
assert approval_path.is_relative_to(BASE)
approval = read(approval_path)
assert approval['schema'] == 'h4-root-kr0-eighteen-qualification-v1' and approval['reviewer'] == 'root'
assert approval['proposal_sha256'] == sha(proposal_path)
assert approval['reviewed_exact_actual_named_causes_origins_profile_and_restore'] is True
assert approval['approved_payload_ids'] == sorted(row['id'] for row in proposal['rows'])
assert approval['preserved_supersessions_zero_credit'] == proposal['original_obligations']['root_superseded_zero_credit']
assert approval['phase_acceptance'] is False
for relative,digest in proposal['pinned_inputs'].items():
    assert sha(BASE/relative) == digest,relative
parent_path = BASE/proposal['parent']
assert sha(parent_path) == proposal['parent_sha256']
record = copy.deepcopy(read(parent_path))
assert len(record['kill_table']) == record['total_accepted'] == 972
seen = {key(row):row['id'] for row in record['kill_table']}
assert len(seen) == 972
for candidate in proposal['rows']:
    assert candidate['same_complete_payload_as'] is None and key(candidate) not in seen
    row = {name:candidate[name] for name in ('id','origin','description','path','base_sha256','mutant_sha256','targets','primary_nodes','raw_status','native_log','native_log_sha256','peer_review_sha256','actual_failure_signatures')}
    row.update(status='ACCEPTED_CAUSAL_H4_KILL',qualification_kind='STRICT_ACTUAL_NAMED_ASSERTION',root_qualification_sha256=sha(approval_path),scope_limit=candidate['causal_summary'])
    record['kill_table'].append(row)
    seen[key(row)] = row['id']
assert len(record['kill_table']) == len(seen) == 990
record['packs'].append({'label':'KR0-18-CEF','source_head':proposal['source_head'],'actual_physical_trials':18,
                        'original_obligations':20,'accepted_new_unique':18,'superseded_zero_credit':2,'own20_extra':0,
                        'raw_statuses':{'KILLED_CANDIDATE':18},'proposal_sha256':sha(proposal_path),
                        'peer_review_sha256':proposal['peer_review_sha256'],'root_qualification_sha256':sha(approval_path)})
record.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST990',total_accepted=990,unique_complete_target_edits=990,
              parent_receipt_sha256=sha(parent_path),H4_full_acceptance=False,phase_acceptance=False,remaining=proposal['remaining_after_candidate'])
record['KR0_originals_resolution']={'proposal_sha256':sha(proposal_path),'root_qualification_sha256':sha(approval_path),
                                   'native_eighteen':18,'preserved_root_supersessions_zero_credit':proposal['original_obligations']['root_superseded_zero_credit'],
                                   'tested_frozen_CEF_only':True}
output = H4/'acceptance/first990.json'
assert not output.exists()
output.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
assert sha(parent_path) == proposal['parent_sha256']
print(json.dumps({'status':record['status'],'accepted_unique':990,'added_payloads':18,'superseded_zero_credit':2,'sha256':sha(output),'phase_acceptance':False}))
