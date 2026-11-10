import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

b = Path(__file__).parent
sha = lambda data: hashlib.sha256(data).hexdigest()
archive = b / 'KIT_EACH_REMOVE_bcf.zip'
assert sha(archive.read_bytes()) == '2adc3a19761014842e4f50b82b7586a798a9df8a9566a2d9242d861cbe403573'
manifest = json.loads((b / 'KIT_EACH_REMOVE_bcf_MANIFEST.json').read_text(encoding='utf-8'))
home = b / 'UID_KIT_EACH_REMOVE_IMMUTABLE_INPUT'
home.mkdir(exist_ok=True)
with zipfile.ZipFile(archive) as z:
    assert set(z.namelist()) == {row['path'] for row in manifest['files']}
    for row in manifest['files']:
        data = z.read(row['path'])
        assert len(data) == row['bytes'] and sha(data) == row['sha256']
        target = home / row['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
spec = importlib.util.spec_from_file_location('uid_each_remove_fixed', home / 'kit_controls.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
kit = m.Kit()
subject = kit.text['09-rollback.rsc']
base = m.state_before_09(kit.owned)
healthy = m.execute(subject, base)
assert healthy['error'] is None and len(healthy['removed']) == 54
rows = []
for field in ('root-dir', 'layer-dir', 'interface', 'tag'):
    changed = []
    def drift(tables):
        if changed:
            return
        row = next(r for r in tables['/container'] if r['name'] == 'trader-si9b-wsx')
        changed.append(row[field])
        row[field] = 'SIM-CHANGED-AFTER-FIRST-OWNED-REMOVE'
    result = m.execute(subject, base, hooks=(('REMOVED', drift),))
    assert changed and result['error'] and len(result['removed']) == 1
    assert result['removed'][0][1]['name'] == 'trader-si9b-ws'
    assert len(result['tables']['/container']) == len(base['/container']) - 1
    target = next(r for r in result['tables']['/container'] if r['name'] == 'trader-si9b-wsx')
    target[field] = changed[0]
    restored = m.execute(subject, result['tables'])
    assert restored['error'] is None and len(restored['removed']) == 53
    rows.append({'field': field, 'error': result['error'], 'legitimate_prefix_removals': 1, 'retained_objects': 53, 'restored_removals': 53})
record = {'format':'uid.kit.same-open1-fixed-review.v1', 'disposition':'CLOSED0_SOURCE_ONLY', 'archive_sha256':sha(archive.read_bytes()), 'manifest_files_verified':len(manifest['files']), 'healthy_removals':54, 'independent_changed_scope':rows, 'prior_247_253_15_replayed':False, 'qualification':'HOST_ORIGINAL_PARSED_SCRIPT_DATA_ONLY_NOT_NATIVE', 'source_edits':False, 'operator_ready':False, 'holds':['Actual U0 getters/log capacities and original carrier census', 'Actual U1 IDs/fields/native namespace associations and Q3 mode/identity checks', 'Root original PRE_U2/RETIRE ACK and measured complete ACK size <=65536', 'Whole-container exit UNMEASURED; child wait only producer completion', 'Partial01 before original U1 remains HOLD/debt, no automatic rollback/adoption', 'Root exclusive window/current source gates and reviewed final rendering before effects']}
out = b / 'UID_KIT_EACH_REMOVE_FIXED_REVIEW.json'
out.write_text(json.dumps(record,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(sha(out.read_bytes()))
print(json.dumps(record))
