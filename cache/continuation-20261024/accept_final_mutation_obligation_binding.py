from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/continuation-20261024'
proposal = base / 'final-integrated-batch-review/dddaf3b505/h4-obligation-closure-proposed.json'

def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

assert pin(proposal)['sha256'] == 'ef3f6d5cad3560d65a82320e72bfc9c3bf4705e0d90e8b8a00f3a1a041149a0c'
document = json.loads(proposal.read_bytes())
assert document['candidate_head'] == 'dddaf3b50576d68acd9c160b73c90c92e42835b2'
assert document['candidate_manifest_sha256'] == '3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783'
for entry in document['evidence'].values():
    path = Path(entry['path']).resolve()
    assert path.is_relative_to(base) and path.is_file() and not path.is_symlink()
    assert pin(path)['sha256'] == entry['sha256']
counts = document['accounting']
assert counts['original_obligations'] == 1031
assert counts['causally_covered_original_obligations'] + counts['documented_equivalences_zero_credit'] + counts['approved_supersessions_zero_credit'] == 1031
assert counts['unresolved_original_obligation_rows'] == 0
assert counts['original_task_distinct_complete_payloads'] + counts['genuinely_new_own_faults_proved'] + counts['literal_native_INDEP02_proved'] == counts['accepted_distinct_complete_payloads'] == 1005
assert counts['genuinely_new_own_faults_proved'] == 20 and counts['literal_native_INDEP02_proved'] == 1
dispositions = json.loads(Path(document['evidence']['original1031_dispositions']['path']).read_bytes())
assert dispositions['counts']['unresolved_original_rows'] == 0
assert sum(sum(values.values()) for values in dispositions['per_task_counts'].values()) == 1031
receipt = {
    'schema': 'phase4-source-bound-mutation-obligation-qualification-v1',
    'status': 'ROOT_ACCEPTED_SOURCE_BOUND_MUTATION_OBLIGATIONS_CLOSED',
    'source_head': document['candidate_head'],
    'manifest_sha256': document['candidate_manifest_sha256'],
    'reviewed_proposal': pin(proposal),
    'evidence': document['evidence'],
    'accounting': counts,
    'preserved_qualifications': document['preserved_qualifications'],
    'root_review': 'Lead inspected complete-payload acceptance, source/default-path/fixture applicability, final exact13 financial and18 protected guard/scanner bindings, the1031 per-obligation dispositions, equivalence/supersession and alias accounting; no new execution or retrospective native-status rewrite.',
    'source_bound_mutation_obligations_closed': True,
    'H4_gate_green': False,
    'H4_full_acceptance': False,
    'phase_acceptance': False,
    'still_open': document['still_open'],
    'new_executions': 0,
    'new_credit': 0,
    'aliases_extra_credit': 0,
}
out = base / 'h4-execution/acceptance/source-bound-obligations-final-dddaf3.json'
with out.open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(receipt, stream, indent=2)
    stream.write('\n')
print(json.dumps({'receipt': pin(out), 'source_bound_mutation_obligations_closed': True, 'phase4_acceptance': False, 'new_executions': 0}), flush=True)
