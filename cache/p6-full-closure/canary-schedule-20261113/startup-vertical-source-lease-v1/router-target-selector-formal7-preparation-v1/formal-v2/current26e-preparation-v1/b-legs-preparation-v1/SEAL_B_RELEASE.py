from pathlib import Path
import argparse
import hashlib
import importlib.util
import json

D = Path(__file__).parent
C = D.parent
parser = argparse.ArgumentParser()
parser.add_argument('--a-reuse-json', type=Path, required=True)
parser.add_argument('--a-reuse-sha256', required=True)
parser.add_argument('--queue-json', type=Path, required=True)
parser.add_argument('--queue-sha256', required=True)
args = parser.parse_args()
def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
def requested(path, digest):
    result = pin(path)
    assert result['sha256'] == digest
    return result
release = json.loads((D / 'RELEASE_FIXED_DRAFT.json').read_text(encoding='utf-8'))
assert release.pop('missing_before_release') == ['default_pg_qualification', 'original845_reader_qualification', 'a_reuse_admission', 'queue_release']
release['status'] = 'CURRENT_B_RELEASE_SEALED'
release['default_pg_qualification'] = pin(C / 'DEFAULT_PG_QUALIFIED.json')
release['original845_reader_qualification'] = pin(C / 'ORIGINAL845_READER_QUALIFIED.json')
release['a_reuse_admission'] = requested(args.a_reuse_json, args.a_reuse_sha256)
release['queue_release'] = requested(args.queue_json, args.queue_sha256)
driver = D / 'RUN_B_LEGS.py'
assert hashlib.sha256(driver.read_bytes()).hexdigest() == release['b_driver_sha256']
spec = importlib.util.spec_from_file_location('current_b_release_guard', driver)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original, sequence, snapshots = module.load_fixed()
cut, scope, tools, run_id = module.qualify(original, release, snapshots)
path = D / 'RELEASE.json'
assert not path.exists()
path.write_text(json.dumps(release, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'release': pin(path), 'source': cut, 'scope': scope, 'run_id': run_id}))
