from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
old_raw = (root / 'acceptance/first302.json').read_bytes()
assert sha(old_raw) == '1ca34125920b6f9c2963dbd7a84cd387c2234ef19ce9435f34cc38f7a65ac049'
record = json.loads(old_raw)
peer_raw = (root / 'packs/r11-57-cef/handoff-runtime-review.json').read_bytes()
assert sha(peer_raw) == 'c399c1acdbbdbbe3db2c452362ed005846572537e3a0bb937691889605838942'
peer = json.loads(peer_raw)
assert peer['status'] == 'CLOSED_INDEPENDENT_R11_57_RUNTIME_REVIEW_54_STRICT_3_SEMANTIC_EXCEPTION_HOLDS' and peer['issues'] == []
native = json.loads((root / 'runs/R11-57-CEF/results.json').read_bytes())
launcher = json.loads((root / 'launchers/R11-57-CEF-result.json').read_bytes())
assert native['summary'] == {'KILLED_CANDIDATE': 54, 'INFRA': 3} and launcher['exit'] == 3
assert native['source_unchanged'] and native['private_fully_restored'] and native['completed_selected_rows']
accepted = [row for row in native['results'] if row['status'] == 'KILLED_CANDIDATE']
assert len(accepted) == 54
for row in accepted:
    record['kill_table'].append({'id': row['id'], 'path': row['path'], 'status': 'ACCEPTED_CAUSAL_H4_KILL',
        'base_sha256': row['base_sha256'], 'mutant_sha256': row['mutant_sha256'],
        'primary_nodes': row['primary_nodes'], 'native_log': str(root / 'runs/R11-57-CEF' / row['log']),
        'peer_review_sha256': sha(peer_raw), 'scope_limit': 'Strict actual original named contract assertion; no unexpected constructor or infrastructure failure credited'})
assert len(record['kill_table']) == len({row['id'] for row in record['kill_table']}) == 356
assert len({(row['path'], row['mutant_sha256']) for row in record['kill_table']}) == 356
record.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST356', total_accepted=356, unique_complete_target_edits=356,
              parent_receipt_sha256=sha(old_raw))
record['packs'].append({'label': 'R11-57-CEF', 'accepted': 54, 'source_head': native['source_head'],
                        'review_sha256': sha(peer_raw), 'launcher_log_sha256': launcher['log_sha256']})
record['preserved_unaccepted_raw_trials'].extend({'label': 'R11-57-CEF', 'id': row['id'], 'raw_status': 'INFRA',
    'credit_for_this_trial': 0, 'diagnosis': 'Call-phase alias corruption leads to native InvalidCommit, requiring exact semantic-failure review; not an import/setup fault'} for row in native['results'] if row['status'] == 'INFRA')
record['remaining'] = 'All original H4 obligations not yet qualified, including R0-R8 running169, R11 newly reviewed165(159unique plus6R9duplicate-fault/new-P9-witness extensions0extra), remaining201 R11source reviews, semantic/composite/anchor/selector debts; authoritative H4gate and V remain open. Phase4 user priority; P5 preparation preserved/deferred.'
out = root / 'acceptance/first356.json'
assert not out.exists()
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'accepted': 356, 'receipt_sha256': sha(out.read_bytes()), 'H4_full_acceptance': False, 'phase_acceptance': False}))
