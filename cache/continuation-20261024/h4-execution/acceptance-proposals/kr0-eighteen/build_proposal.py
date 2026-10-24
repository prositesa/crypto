"""Prepare only an offline acceptance candidate. Does not apply acceptance."""
from pathlib import Path
import hashlib
import json

BASE = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
H4 = BASE/'.cache/continuation-20261024/h4-execution'
PACK = H4/'packs/kr0-18-cef'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())


def key(row):
    targets = row.get('targets') or [{'path':row['path'],'mutant_sha256':row['mutant_sha256']}]
    return tuple(sorted((t['path'].replace('\\','/'),t['mutant_sha256']) for t in targets))


peer_path = PACK/'mv14-runtime-review.json'
assert sha(peer_path) == '6265abf8e4e7512f981385f7bc48cb8f29aa0e048d1eff10cceb0c7c0917e546'
peer = read(peer_path)
parent_path = H4/'acceptance/first972.json'
assert sha(parent_path) == '368bf296b76acc35cee4742a90d68f31b9fd1ec4e795e2251a29d1a8c0f3c196'
parent = read(parent_path)
assert len(parent['kill_table']) == parent['total_accepted'] == 972
pinned = dict(peer['pinned_inputs'])
for path in [peer_path,PACK/'mv14_audit.py',PACK/'preparation-review.json',PACK/'18-bodies.patch',PACK/'root-two-supersessions.json']:
    pinned[path.relative_to(BASE).as_posix()] = sha(path)
for relative,digest in pinned.items():
    assert sha(BASE/relative) == digest,relative
seen = {key(row):row['id'] for row in parent['kill_table']}
assert len(seen) == 972
rows = []
for item in peer['rows']:
    assert key(item) not in seen
    seen[key(item)] = item['id']
    rows.append({
        'id':item['id'],'origin':item['origin'],'description':item['description'],
        'path':item['path'],'base_sha256':item['base_sha256'],'mutant_sha256':item['mutant_sha256'],
        'targets':[{'path':item['path'],'base_sha256':item['base_sha256'],'mutant_sha256':item['mutant_sha256']}],
        'primary_nodes':item['primary_nodes'],'raw_status':item['raw_status'],
        'native_log':str(H4/'runs/KR0-18-CEF'/item['log']),'native_log_sha256':item['log_sha256'],
        'peer_review_sha256':sha(peer_path),'causal_summary':item['causal_review'],
        'actual_failure_signatures':item['actual_failures'],
        'actual_target_before':item['actual_target_before'],'actual_target_after':item['actual_target_after'],
        'qualification_proposed':'STRICT_ACTUAL_NAMED_ASSERTION_ROOT_REVIEW_REQUIRED',
        'same_complete_payload_as':None,'own20_extra':0
    })
assert len(rows) == 18 and len(seen) == 990
proposal = {
    'schema':'h4-kr0-eighteen-acceptance-proposal-v1','status':'PROPOSAL_ONLY_ROOT_REVIEW_AND_EXPLICIT_QUALIFICATION_REQUIRED',
    'parent':parent_path.relative_to(BASE).as_posix(),'parent_sha256':sha(parent_path),
    'parent_accepted_unique':972,'candidate_new_unique_payloads':18,'candidate_total_if_root_accepts':990,
    'pack_label':'KR0-18-CEF','source_head':peer['source_head'],'source_files':1257,
    'bundle_sha256':peer['bundle_sha256'],'catalogue_sha256':peer['catalogue_sha256'],
    'peer_review':peer_path.relative_to(BASE).as_posix(),'peer_review_sha256':sha(peer_path),
    'runtime':{'physical_trials':18,'fresh_green_baseline_groups':17,'fresh_native_pytest_processes':35,
               'case_executions':1141,'call_assertion_failures':87,'raw_statuses':{'KILLED_CANDIDATE':18},
               'source_unchanged':True,'private_fully_restored':True,'profile':'gate','max_examples':500,
               'restored_pytest_executions':0,'restore_proof':'Each original-byte backup/recovery and all1257 source/private inventories exact'},
    'original_obligations':{'original_total':20,'actual_candidate_kills':18,'root_superseded_zero_credit':peer['zero_credit_supersessions']},
    'payload_dedup':{'identity':'Sorted complete targets[] (normalized path, mutant_sha256), including parent composites',
                     'parent_unique':972,'cross_parent_duplicates':0,'internal_duplicates':0,'combined_if_approved':990},
    'rows':rows,'pinned_inputs':pinned,
    'remaining_after_candidate':'KR12 prerequisite14 and guard/kernel independence/current repairs plus remaining H4/V/ARM/thorough/scope/public exit; no entirePhase4 closure inferred.',
    'limits':peer['limitations'], 'own20_extra':0,'acceptance_applied':False,'H4_full_acceptance':False,'phase_acceptance':False
}
out = HERE/'acceptance-proposal.json'
out.write_text(json.dumps(proposal,indent=2)+'\n',encoding='utf-8',newline='\n')
review = {'status':'CACHE_ONLY_CANDIDATE_READY_FOR_ROOT_REVIEW_NOT_APPLIED','proposal_sha256':sha(out),
          'parent_sha256':sha(parent_path),'peer_review_sha256':sha(peer_path),
          'potential_new_unique':18,'potential_total':990,'actual_originals_18_plus_root_superseded2_credit0':True,
          'metadata_only_full_payload_dedup_against_first972':True,'sealed_input_files_verified':len(pinned),
          'no_tests_project_imports_Docker_mutations_or_source_edits':True,'no_ledger_modified':True,
          'H4_full_acceptance':False,'phase_acceptance':False}
(HERE/'review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'proposal_sha256':sha(out),'review_sha256':sha(HERE/'review.json'),'sealed_inputs':len(pinned),'added_candidate_payloads':18,'potential_total':990,'applied':False}))
