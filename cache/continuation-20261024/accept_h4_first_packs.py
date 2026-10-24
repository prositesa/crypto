from pathlib import Path
import hashlib
import json

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
checks = [('OWN20-0431127', 'own20/mv14-runtime-review.json', '013d7949128078123193d5420840b3b7634c7173803c46b33099b318193f4922', 20),
          ('R10-0431127', 'r10-reviewed/handoff-runtime-review.json', '61da845473d19125cd6e5336bc8b1b91ddc4f2d0212cbf974f15e6ddd95588c9', 56)]
accepted, tables = [], []
for label, peer_name, peer_pin, count in checks:
    peer_path = cache / 'h4-execution/packs' / peer_name
    peer_raw = peer_path.read_bytes()
    assert hashlib.sha256(peer_raw).hexdigest() == peer_pin
    peer = json.loads(peer_raw)
    assert str(peer['status']).startswith('CLOSED') and peer.get('issues', []) == []
    native = json.loads((cache / 'h4-execution/runs' / label / 'results.json').read_bytes())
    launch = json.loads((cache / 'h4-execution/launchers' / (label + '-result.json')).read_bytes())
    assert launch['exit'] == 0 and native['source_unchanged'] and native['private_fully_restored'] and native['completed_selected_rows']
    assert native['summary'] == {'KILLED_CANDIDATE': count}
    assert len(native['results']) == count
    for row in native['results']:
        accepted.append({'id': row['id'], 'path': row['path'], 'status': 'ACCEPTED_CAUSAL_H4_KILL',
                         'base_sha256': row['base_sha256'], 'mutant_sha256': row['mutant_sha256'],
                         'primary_nodes': row['primary_nodes'], 'native_log': str(cache / 'h4-execution/runs' / label / row['log']),
                         'peer_review_sha256': peer_pin,
                         'scope_limit': 'normal-form-only' if row['id'].endswith('BRAKE-TIE') else 'actual named assertion contract; no invented unsafe-approval claim'})
    tables.append({'label': label, 'accepted': count, 'source_head': native['source_head'],
                   'review': str(peer_path), 'review_sha256': peer_pin, 'launcher_log_sha256': launch['log_sha256']})
assert len(accepted) == len({row['id'] for row in accepted}) == 76
record = {'status': 'ROOT_ACCEPTED_BOUNDED_H4_FIRST76', 'source_head': '0431127aa1b6b7889d03898bb63f9b39ac77c50a',
          'source_files': 1257, 'own20_new_requirement_evidence': '20 distinct new risk-critical actual assertion kills; source novelty review c1dbf507 and independent runtime013d7949 closed',
          'total_accepted': 76, 'packs': tables, 'kill_table': accepted,
          'H4_full_acceptance': False, 'phase_acceptance': False,
          'remaining': 'Every other required task list/reapplication, explicit blocked/equivalent decisions, full kill table and H4 gate; then final V/SI1/production facts/user checks/approval.'}
out = cache / 'h4-execution/acceptance'
out.mkdir(exist_ok=True)
path = out / 'first76.json'
assert not path.exists()
path.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': record['status'], 'source_head': record['source_head'], 'accepted': 76,
                  'own_new': 20, 'R10_reapplications': 56, 'H4_full_acceptance': False,
                  'receipt_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}), flush=True)
