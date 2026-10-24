from pathlib import Path
import hashlib
import json
import sys

root = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
old_raw = (root / 'acceptance/first299.json').read_bytes()
assert sha(old_raw) == '99dc26790be6a83535e8641ad65b63c7c98528d03a7390b6917ce417ac491d69'
old = json.loads(old_raw)
peer_raw = (root / 'packs/small-contracts-cef/handoff-runtime-review.json').read_bytes()
assert sha(peer_raw) == sys.argv[1]
peer = json.loads(peer_raw)
assert peer['status'].startswith('CLOSED') and peer.get('issues', []) == []
label = 'SMALL-CONTRACTS-CEF'
native = json.loads((root / 'runs' / label / 'results.json').read_bytes())
launch = json.loads((root / 'launchers' / (label + '-result.json')).read_bytes())
assert launch['exit'] == 0 and native['summary'] == {'KILLED_CANDIDATE': 3}
assert native['source_unchanged'] and native['private_fully_restored'] and native['completed_selected_rows']
rows = native['results']
assert {row['id'] for row in rows} == {'H4-R11-C3-M1', 'H4-R11-C3-M22', 'H4-MV14b-COLLECT-VENUES'}
for row in rows:
    assert row['restored_recheck']['status'] == 'BASELINE_PASS'
    old['kill_table'].append({'id': row['id'], 'path': row['path'], 'status': 'ACCEPTED_CAUSAL_H4_KILL',
        'base_sha256': row['base_sha256'], 'mutant_sha256': row['mutant_sha256'],
        'primary_nodes': row['primary_nodes'], 'native_log': str(root / 'runs' / label / row['log']),
        'peer_review_sha256': sha(peer_raw), 'scope_limit': 'Valid native positive commit must bind, or exact two-venue refusal reasons; original assertions retained, no unsafe-approval claim'})
assert len(old['kill_table']) == len({row['id'] for row in old['kill_table']}) == 302
assert len({(row['path'], row['mutant_sha256']) for row in old['kill_table']}) == 302
old.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST302', total_accepted=302, unique_complete_target_edits=302)
old['parent_receipt_sha256'] = sha(old_raw)
old['packs'].append({'label': label, 'accepted': 3, 'source_head': native['source_head'],
    'review_sha256': sha(peer_raw), 'launcher_log_sha256': launch['log_sha256']})
old['small_contracts_resolution'] = 'Two previously unexecuted C3 original mutants fail via exact native pytest.fail.Exception at valid positive commits; classifier proof bounded to real pytest9.1.1 assertion identity. COLLECT standalone original second-selector trial gives one genuine reason-contract assertion; original mixed exception+assertion INFRA trial remains unmodified0credit. All3 original-source restored rechecks green. No raw ValueError/IndexError/Inexact policy widening.'
old['remaining'] = 'R0-R8 unexecuted174eligible/32reviewholds; R11 original task table remaining466 plus41historicalexclusions0credit (extension-v3 has57 static eligible unexecuted,401originals unreviewed;2originalC3 now accepted separately);4CTX and rawsemanticexceptionpolicies; unknown distinct historical KR1first-table authority if no original table found; full obligation table/H4gate; finalV/SI1/production3facts/usercommands. Never repeat closed302 without a concrete source/witness change or explicit final-gate requirement.'
out = root / 'acceptance/first302.json'
assert not out.exists()
out.write_text(json.dumps(old, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'accepted': 302, 'unique_full_edits': 302, 'receipt_sha256': sha(out.read_bytes()), 'H4_full_acceptance': False}))
