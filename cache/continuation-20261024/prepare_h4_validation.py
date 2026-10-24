from pathlib import Path
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
archive = cache / 'linux-archives/P4-RESIDUAL-CLOSURE'
harness = cache / 'h4-execution/harness'
manifest_raw = (archive / 'manifest.json').read_bytes()
manifest = json.loads(manifest_raw)
review = json.loads((harness / 'root-source-review.json').read_text(encoding='utf-8'))
assert review['status'] == 'CLOSED_FOR_BOUNDED_RUNTIME_VALIDATION_ONLY'
proposal_raw = (harness / 'smoke-proposal.json').read_bytes()
assert hashlib.sha256(proposal_raw).hexdigest() == 'bb215d2cead42e927d1d10855e73dd769198b107dc139f0f50047cf2ebc09d93'
proposal = json.loads(proposal_raw)
pack = {'schema': 'h4-pack-v1', 'pack_id': 'VALIDATION-0431127',
        'source_head': manifest['head'],
        'source_manifest_sha256': hashlib.sha256(manifest_raw).hexdigest(),
        'source_archive_sha256': manifest['archive_sha256'], 'mutations': []}
target = proposal['target_path']
for index, row in enumerate(proposal['mutations']):
    pack['mutations'].append({'id': row['id'],
        'origin': {'task': 'HARNESS-VALIDATION-ZERO-CREDIT', 'id': row['id'],
                   'catalogue': str(harness / 'smoke-proposal.json'),
                   'sha256': hashlib.sha256(proposal_raw).hexdigest(), 'row_index': index},
        'description': row.get('causal_oracle', row.get('equivalence_rationale')),
        'requirement': 'Validate faithful quote-age assertion, equivalent survivor and import infrastructure classification; zero H4 credit.',
        'path': target, 'base_sha256': manifest['files'][target],
        'application': {'kind': 'scoped_replace', 'scope': row['scope'], 'old': row['old'], 'new': row['new'], 'expected_matches': 1},
        'tests': proposal['tests'], 'primary_nodes': proposal['primary_nodes'],
        'target_kind': proposal['target_kind'], 'status': 'READY',
        'disposition': 'Root reviewed exact bounded validation only; expected ' + row['expected'] + '; no H4 credit.',
        'expected_assertion': row['expected_assertion'], 'validation_expected_status': row['expected']})
output = cache / 'h4-execution/validation'
output.mkdir(exist_ok=True)
catalogue = output / 'catalogue-0431127.json'
assert not catalogue.exists()
catalogue.write_text(json.dumps(pack, indent=2) + '\n', encoding='utf-8')
bundle = cache / 'h4-execution/bundles/VALIDATION-0431127'
command = [sys.executable, '-I', str(harness / 'host.py'), 'prepare',
    '--source', str(archive / 'source'), '--manifest', str(archive / 'manifest.json'),
    '--archive', str(archive / 'source.zip'), '--catalogue', str(catalogue),
    '--bundle-dir', str(bundle), '--image-id', 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba',
    '--purpose', 'harness-validation']
subprocess.run(command, cwd=root, check=True)
print(json.dumps({'catalogue_sha256': hashlib.sha256(catalogue.read_bytes()).hexdigest(),
                  'bundle_sha256': hashlib.sha256((bundle / 'bundle.json').read_bytes()).hexdigest(),
                  'status': 'PREPARED_NOT_RUN'}), flush=True)
