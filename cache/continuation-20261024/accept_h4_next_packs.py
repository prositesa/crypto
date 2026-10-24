from pathlib import Path
import hashlib
import json
import sys

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
root = cache / 'h4-execution'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
first_raw = (root / 'acceptance/first76.json').read_bytes()
assert sha(first_raw) == '2e2d3ca309e593505241809f477551876ac22f02789c7cd1d0280c9b0aba45d1'
first = json.loads(first_raw)
accepted = first['kill_table'].copy()
packs = first['packs'].copy()
checks = [
    ('R9-0431127', 'r9-reviewed/handoff-runtime-review.json', '1ce0004c4f1bf5cf812067588821ef74d0ea3243ad01bec4d07a9097fb25d3bd', 129, 0, {'KILLED_CANDIDATE': 129, 'SURVIVED': 1}),
    ('REMAINING-0431127', 'remaining-reviewed/kr4-runtime-review.json', '2243c6eaacd7b9447815691822624f5a6683770e1dc2cd36a8f7423e264cdd3d', 93, 3, {'KILLED_CANDIDATE': 93, 'INFRA': 1}),
]
optional = root / 'packs/r9-041-boundary/handoff-runtime-review.json'
assert optional.exists(), 'Wait for independent native041 review'
checks.append(('R9-041-BOUNDARY', 'r9-041-boundary/handoff-runtime-review.json', sys.argv[1], 1, 0, {'KILLED_CANDIDATE': 1}))
quarantined = []
for label, peer_name, peer_pin, count, code, summary in checks:
    peer_raw = (root / 'packs' / peer_name).read_bytes()
    assert sha(peer_raw) == peer_pin
    peer = json.loads(peer_raw)
    if label == 'R9-0431127':
        assert peer['manual_review_complete'] and peer['independently_accepted_reapplication_kills'] == 129
        assert len(peer['issues']) == 1 and peer['issues'][0]['id'] == 'H4-R9-R9-M02-041'
    elif label == 'REMAINING-0431127':
        conclusion = peer['independent_raw_review_conclusion']
        assert conclusion['status'] == 'CLOSED_RAW_PROOF_WITH_ONE_EXPLICIT_POLICY_REJECTED_MIXED_TRIAL'
        assert peer['counts']['independently_validated_actual_primary_candidates'] == 93
        assert conclusion['aliases12_all_original_named_witnesses_fail'] and conclusion['alias_extra_unique_credit'] == 0
        assert len(peer['issues']) == 1 and peer['issues'][0]['detail']['id'] == 'H4-MV14b-COLLECT-VENUES'
    else:
        assert peer['status'].startswith('CLOSED') and peer.get('issues', []) == []
    native = json.loads((root / 'runs' / label / 'results.json').read_bytes())
    launch = json.loads((root / 'launchers' / (label + '-result.json')).read_bytes())
    assert launch['exit'] == code and native['summary'] == summary
    assert native['source_unchanged'] and native['private_fully_restored'] and native['completed_selected_rows']
    current = []
    for row in native['results']:
        if row['status'] != 'KILLED_CANDIDATE':
            quarantined.append({'label': label, 'id': row['id'], 'raw_status': row['status'], 'credit_for_this_trial': 0})
            continue
        current.append({'id': row['id'], 'path': row['path'], 'status': 'ACCEPTED_CAUSAL_H4_KILL',
                        'base_sha256': row['base_sha256'], 'mutant_sha256': row['mutant_sha256'],
                        'primary_nodes': row['primary_nodes'], 'native_log': str(root / 'runs' / label / row['log']),
                        'peer_review_sha256': peer_pin,
                        'scope_limit': 'actual retained named financial/report/validation contract; evaluator omissions still safely refused by verifier are not unsafe approvals'})
    assert len(current) == count
    accepted.extend(current)
    packs.append({'label': label, 'accepted': count, 'source_head': native['source_head'],
                  'review_sha256': peer_pin, 'launcher_log_sha256': launch['log_sha256']})
assert len(accepted) == len({row['id'] for row in accepted}) == 299
assert len({(row['path'], row['mutant_sha256']) for row in accepted}) == 299
proof_path = root / 'packs/r9-reviewed/071-076-current-proof.json'
proof_raw = proof_path.read_bytes()
assert sha(proof_raw) == '4480e0f5c6c177746f9bb1647ec3dd9d8c4e43915ae408bedd6be3f7c91f47e0'
proof = json.loads(proof_raw)
assert proof['status'] == 'PROVED_EQUIVALENT_ON_CURRENT_NATIVE_PRODUCTION_DOMAIN_EXPLICIT_TYPE_DOMAIN_LIMIT'
old_bundle = json.loads((root / 'bundles/R9-0431127/bundle.json').read_bytes())
new_bundle = json.loads((root / 'bundles/R9-041-BOUNDARY/bundle.json').read_bytes())
source_changes = {name for name, pin in new_bundle['source_files'].items() if old_bundle['source_files'][name] != pin}
assert source_changes == {'docs/HANDOFF.md', 'tests/unit/risk/test_engine_boundaries.py'}
source_review = root / 'packs/r9-reviewed/041-test-source-review.json'
assert sha(source_review.read_bytes()) == 'd7d6f6ceddc87b18b9c6606f3a62bbf23a7b0d7d08d74012dc7da3895cbb2a05'
record = {
    'status': 'ROOT_ACCEPTED_BOUNDED_H4_FIRST299', 'total_accepted': 299,
    'unique_complete_target_edits': 299, 'kill_table': accepted, 'packs': packs,
    'preserved_unaccepted_raw_trials': quarantined,
    '041_resolution': 'Old043 source15PASS remains SURVIVED0credit; separate currentCEF three new adjacent boundary cases expose exact same mutant at equality, followed by restored-original3PASS. This is one new accepted kill, not two.',
    'R9_disposition': {'causal_kills': 130, 'original_equivalents_zero_credit': 10,
                        '071_076_native_production_domain_equivalents_zero_credit': 2,
                        'scope_limit': 'Native builder/caller same-uses invariant only, not arbitrary inconsistent manually built dataclasses',
                        'proof_sha256': sha(proof_raw)},
    'remaining_disposition': '93 accepted unique edits,12report/payload aliases zero extra credit,4CTX semantic exception policy holds; original COLLECT-VENUES mixed call exception+assertion remains INFRA0credit and is not relabeled.',
    'causal_reuse': 'Source043 toCEF only adds independent three-case test+HANDOFF; production316 and all other1255pins unchanged, original39 test ASTs/bytes retained. Saved peer source review proves all129 original named R9 bodies unchanged. Existing completed campaigns are not rerun.',
    'H4_full_acceptance': False, 'phase_acceptance': False,
    'remaining': 'R0-R8 unexecuted174 plus32 review holds; R11 unexecuted37eligible/472blocked in extension-v2, including2explicitpytest.fail policy holds to validate next; COLLECT single original assertion selection validation;4CTX and semantic exceptions; full global obligation table/H4gate; finalV/SI1/productionfacts/usercommands.'
}
out = root / 'acceptance/first299.json'
assert not out.exists()
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'accepted': 299, 'unique_full_edits': 299, 'receipt_sha256': sha(out.read_bytes()), 'H4_full_acceptance': False}))
