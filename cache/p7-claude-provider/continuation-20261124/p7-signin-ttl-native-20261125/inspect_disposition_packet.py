"""Root data-only inspection of the prepared P7 disposition packet; no execution."""
from pathlib import Path
import hashlib
import json
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/p7-claude-provider/continuation-20261124/p7-test2-ttl-disposition-20261125'
OUT = Path(__file__).with_name('DISPOSITION_PACKET_PARENT.json')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

assert not OUT.exists()
manifest = json.loads((A / 'MANIFEST.json').read_bytes())
assert digest(A / 'MANIFEST.json') == '4be9c2ca90148227f42d65687177ebe4ec2bfb4440f28791a70b4ce172675546'
for name, expected in manifest['files'].items():
    assert digest(A / name) == expected, name
assert digest(A / 'NATIVE_PROGRAM.py.txt') == manifest['native_program_sha256']
packet = A / 'P7-TEST2-TTL-DISPOSITION-PREPARATION.zip'
assert digest(packet) == '433ae58fdbfcb08162bd211ee9d75fda1f0c4cd8f17799228191f0891d30465f'
with zipfile.ZipFile(packet) as saved:
    assert saved.testzip() is None
    packet_names = saved.namelist()
    assert len(packet_names) == 49 and len(set(packet_names)) == 49
    for name in packet_names:
        if name.startswith('original-linux-archives/'):
            current = C / '.cache/integration/run-logs' / Path(name).name
        else:
            current = A / name
        assert saved.read(name) == current.read_bytes(), name
result = json.loads((A / 'FINAL_RESULT.json').read_bytes())
archives = []
for run in result['runs']:
    archive = Path(run['archive'])
    assert digest(archive) == run['archive_sha256']
    receipt = Path(run['receipt'])
    assert digest(receipt) == run['receipt_sha256']
    raw = json.loads(receipt.read_bytes())
    assert raw['state'] == 'TERMINAL' and raw['exit'] == 0
    assert raw['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    with zipfile.ZipFile(archive) as saved:
        assert saved.testzip() is None
        assert set(saved.namelist()) == set(run['archive_members'])
        for name in run['actual_gate_leaves']:
            assert name in saved.namelist()
        assert saved.read('receipts/' + run['label'] + '.json') == receipt.read_bytes()
    assert run['owned_frozen_removed'] and run['incident_source_held']
    assert not (C / '.cache/integration/frozen' / run['label']).exists()
    archives.append({'label': run['label'], 'count': run['count'], 'sha256': run['archive_sha256'], 'members': len(run['archive_members']), 'applicability': run['applicability']})
assert Path(manifest['source']).is_dir()
record = {
    'purpose': 'ROOT_DATA_ONLY_PACKET_INSPECTION_NO_NATIVE_OR_EFFECT_EXECUTION',
    'manifest_sha256': digest(A / 'MANIFEST.json'),
    'packet_sha256': digest(packet),
    'packet_members_byte_verified': len(packet_names),
    'pinned_files_verified': len(manifest['files']),
    'native_program_sha256': manifest['native_program_sha256'],
    'archives': archives,
    'same_complete_effect_review': 'PENDING_SEPARATE_RECORD',
    'incident_source_preserved': True,
    'native_postdelete_2s_timing': 'UNMEASURED_NOT_CREDITED',
    'effects_executed': False,
    'case_or_phase_acceptance': False,
}
OUT.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(OUT), 'sha256': digest(OUT), 'packet_members': len(packet_names), 'archives': archives}))
