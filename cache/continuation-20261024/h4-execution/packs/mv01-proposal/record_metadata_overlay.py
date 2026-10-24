"""Preserve proposed stronger kinds separately; keep root-launched proposal byte-exact."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / 'metadata-overlay-v2'
OUT.mkdir(exist_ok=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


before = json.loads((HERE/'catalogue.before-target-kind-correction.json').read_bytes())
after = json.loads((HERE/'catalogue.json').read_bytes())
expected = {'H4-MV0-M0-5': ('source_text', 'python_module'),
            'H4-MV0-M0-6': ('source_text', 'python_module'),
            'H4-MV0-M0-7': ('source_text', 'metadata')}
changes = []
assert before.keys() == after.keys()
assert {key: value for key, value in before.items() if key != 'mutations'} == {key: value for key, value in after.items() if key != 'mutations'}
for old, new in zip(before['mutations'], after['mutations'], strict=True):
    if old != new:
        assert {key: value for key, value in old.items() if key != 'target_kind'} == {key: value for key, value in new.items() if key != 'target_kind'}
        assert expected.pop(old['id']) == (old['target_kind'], new['target_kind'])
        changes.append({'id': old['id'], 'only_field': 'target_kind', 'before': old['target_kind'], 'after': new['target_kind']})
assert not expected
artifacts = {}
for name in ('catalogue', 'create-variants', 'source-and-oracles', 'review'):
    current = HERE/(name+'.json')
    derivative = OUT/(name+'.json')
    current.rename(derivative)
    original = (HERE/(name+'.before-target-kind-correction.json')).read_bytes()
    current.write_bytes(original)
    artifacts[name] = {'root_launched_original_sha256': sha(original), 'proposed_overlay_sha256': sha(derivative.read_bytes())}
generator = HERE/'prepare_proposal.py'
generator.rename(OUT/'prepare_proposal.py.evidence-only')
generator.write_bytes((HERE/'prepare_proposal.before-target-kind-correction.py').read_bytes())
receipt = {'status': 'METADATA_OVERLAY_ONLY_ROOT_LAUNCHED_CATALOGUE_RESTORED_BYTE_EXACT',
           'changes': changes, 'artifacts': artifacts,
           'root_frozen_bundle_or_raw_touched': False, 'native_runs': 0, 'reruns_proposed': 0,
           'provenance': 'Original proposal pointers restored to pre-kind metadata SHA; stronger interpretation is a separate overlay. Current bundle1fb6224a/raw remain untouched.',
           'recovery_of_actual_proof': 'After terminal, read existing module_origins_before/module_origins entries for tests.architecture.rules.scope and target hashes in native trial proofs. Root may qualify actual complete proof without repetition if exact same module and current/mutant hash are already proven. No claim before that audit.',
           'overlay_generator_note': 'Evidence-only former generator, not executable from its new nested path; no imports/tests/source reads are rerun.',
           'H4_credit': 0}
(OUT/'receipt.json').write_bytes((json.dumps(receipt, indent=2, sort_keys=True)+'\n').encode())
print(json.dumps({'status':receipt['status'],'receipt_sha256':sha((OUT/'receipt.json').read_bytes()),'original_catalogue_sha256':sha((HERE/'catalogue.json').read_bytes()),'original_review_sha256':sha((HERE/'review.json').read_bytes())}))
