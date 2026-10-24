"""Root-only offline append after explicit per-row qualification; never runs tests."""
from pathlib import Path
import copy
import hashlib
import json
import sys

BASE = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
H4 = BASE / '.cache/continuation-20261024/h4-execution'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())


def key(row):
    targets = row.get('targets') or [{'path': row['path'], 'mutant_sha256': row['mutant_sha256']}]
    return tuple(sorted((item['path'].replace('\\', '/'), item['mutant_sha256']) for item in targets))


assert len(sys.argv) == 2, 'Pass the separately authored root qualification JSON after reviewing proposal.'
proposal_path = HERE / 'acceptance-proposal.json'
assert sha(proposal_path) == '76e89eeb4725b6c1e5090b33ced82d63f07b8c8d0677eaf493faf3bbc5f714a6'
proposal = read(proposal_path)
approval_path = Path(sys.argv[1]).resolve()
assert approval_path.is_relative_to(BASE)
approval = read(approval_path)
assert approval['schema'] == 'h4-root-mv01-sixteen-qualification-v1'
assert approval['proposal_sha256'] == sha(proposal_path)
assert approval['reviewer'] == 'root'
assert approval['reviewed_exact_fixture_source_trace_and_late_import_proof'] is True
assert approval['phase_acceptance'] is False
assert approval['approved_payload_ids'] == sorted(row['id'] for row in proposal['rows'])
assert approval['semantic_failure_signatures'] == proposal['manual_required_failure_signatures']
assert approval['late_scope_import_ids'] == proposal['late_scope_import_ids']
for relative, digest in proposal['pinned_inputs'].items():
    assert sha(BASE / relative) == digest, relative
parent = BASE / proposal['parent']
record = copy.deepcopy(read(parent))
assert sha(parent) == proposal['parent_sha256']
assert len(record['kill_table']) == record['total_accepted'] == 956
seen = {key(row): row['id'] for row in record['kill_table']}
assert len(seen) == 956
for candidate in proposal['rows']:
    assert candidate['same_complete_payload_as'] is None and key(candidate) not in seen
    row = {name: candidate[name] for name in ('id', 'origin', 'description', 'path', 'base_sha256', 'mutant_sha256', 'targets', 'primary_nodes', 'raw_status', 'native_log', 'native_log_sha256', 'peer_review_sha256')}
    row.update(status='ACCEPTED_CAUSAL_H4_KILL', qualification_kind=candidate['qualification_proposed'].replace('_ROOT_REVIEW_REQUIRED', ''), root_qualification_sha256=sha(approval_path), scope_limit=candidate['causal_summary'], actual_failure_signatures=candidate['failures'])
    if candidate['late_scope_import_qualification_required']:
        row['late_import_proof_qualification'] = proposal['late_scope_import_proof']
    if candidate.get('absence_restored'):
        row['base_absent'] = True
        row['created_file_evidence'] = candidate['created_file_evidence']
    record['kill_table'].append(row)
    seen[key(row)] = row['id']
assert len(seen) == len(record['kill_table']) == 972
record['packs'].append({'label': 'MV01-12-CEF+MV0-M08-FOUR-SPELLINGS-CEF', 'source_head': 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79', 'actual_physical_trials': 16, 'original_obligations': 13, 'accepted_new_unique': 16, 'own20_extra': 0, 'raw_statuses': {'KILLED_CANDIDATE': 14, 'INFRA': 2}, 'per_pack_provenance': proposal['packs'], 'proposal_sha256': sha(proposal_path), 'root_qualification_sha256': sha(approval_path)})
record.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST972', total_accepted=972, unique_complete_target_edits=972, parent_receipt_sha256=sha(parent), H4_full_acceptance=False, phase_acceptance=False, remaining=proposal['remaining_after_candidate'])
record['MV01_originals_resolution'] = {'proposal_sha256': sha(proposal_path), 'root_qualification_sha256': sha(approval_path), 'two_raw_semantic_statuses_preserved': True, 'two_scope_helpers_late_actual_import_not_configure_proof': True, 'thirteen_original_obligations_sixteen_distinct_payloads': True}
output = H4 / 'acceptance/first972.json'
assert not output.exists()
output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
assert sha(parent) == proposal['parent_sha256']
print(json.dumps({'status': record['status'], 'accepted_unique': 972, 'added_payloads': 16, 'original_obligations': 13, 'sha256': sha(output), 'phase_acceptance': False}))
