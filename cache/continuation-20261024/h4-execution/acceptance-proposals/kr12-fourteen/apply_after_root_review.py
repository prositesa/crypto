"""ROOT ONLY offline append after a separately authored actual-cause qualification."""
from pathlib import Path
import copy
import hashlib
import json
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
H4 = ROOT / '.cache/continuation-20261024/h4-execution'
HERE = Path(__file__).parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text(encoding='utf-8'))
def key(row):
    return tuple(sorted((t['path'], t['mutant_sha256']) for t in row.get('targets', [row])))
assert len(sys.argv) == 2, 'Pass separately authored root qualification after actual raw review.'
proposal_path = HERE / 'acceptance-proposal.json'
proposal = read(proposal_path)
qualification_path = Path(sys.argv[1]).resolve()
assert qualification_path.is_relative_to(ROOT)
qualification = read(qualification_path)
assert qualification['schema'] == 'h4-root-kr12-fourteen-qualification-v1' and qualification['reviewer'] == 'root'
assert qualification['proposal_sha256'] == sha(proposal_path)
assert qualification['reviewed_all14_actual_primary_calls_origins_baselines_and_full_restore'] is True
assert qualification['approved_payload_ids'] == [row['id'] for row in proposal['rows']]
assert qualification['own20_extra'] == 0 and qualification['phase_acceptance'] is False
for relative, pin in proposal['pinned_inputs'].items():
    assert sha(ROOT / relative) == pin, relative
parent_path = ROOT / proposal['parent']
assert sha(parent_path) == proposal['parent_sha256']
record = copy.deepcopy(read(parent_path))
assert len(record['kill_table']) == record['total_accepted'] == 991
seen = {key(row) for row in record['kill_table']}
assert len(seen) == 991
for candidate in proposal['rows']:
    assert key(candidate) not in seen and candidate['same_complete_payload_as'] is None
    row = {k: v for k, v in candidate.items() if k not in {'same_complete_payload_as', 'own20_extra'}}
    row.update(status='ACCEPTED_CAUSAL_H4_KILL', qualification_kind='STRICT_ACTUAL_NATIVE_KR12_PRIMARY_CALL_ASSERTIONS',
               root_qualification_sha256=sha(qualification_path))
    record['kill_table'].append(row)
    seen.add(key(row))
assert len(record['kill_table']) == len(seen) == 1005
record['packs'].append({'label': 'KR12-14-0691', 'source_head': proposal['source_head'], 'actual_physical_trials': 14,
    'original_obligations': 14, 'accepted_new_unique': 14, 'own20_extra': 0,
    'raw_statuses': {'KILLED_CANDIDATE': 14}, 'fresh_GREEN_baseline_groups': 13, 'restored_GREEN_processes': 14,
    'proposal_sha256': sha(proposal_path), 'peer_review_sha256': proposal['peer_review_sha256'],
    'root_qualification_sha256': sha(qualification_path)})
record.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST1005', total_accepted=1005, unique_complete_target_edits=1005,
    parent_receipt_sha256=sha(parent_path), H4_full_acceptance=False, phase_acceptance=False,
    remaining=proposal['remaining_after_candidate'])
record['KR12_originals_resolution'] = {'proposal_sha256': sha(proposal_path), 'root_qualification_sha256': sha(qualification_path),
    'bounded_proof': proposal['bounded_closure_proposed'], 'actual_counts': proposal['actual_counts'],
    'old_v1_v2_bad_aliases': proposal['old_v1_v2_bad_aliases'], 'own20_extra': 0}
out = H4 / 'acceptance/first1005.json'
assert not out.exists()
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
assert sha(parent_path) == proposal['parent_sha256']
print(json.dumps({'path': str(out), 'sha256': sha(out), 'accepted_total': 1005, 'phase_acceptance': False}))
