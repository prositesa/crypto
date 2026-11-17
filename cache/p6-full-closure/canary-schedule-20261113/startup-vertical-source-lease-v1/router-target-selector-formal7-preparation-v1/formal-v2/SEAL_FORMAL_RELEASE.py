from pathlib import Path
import argparse
import hashlib
import importlib.util
import json

P = Path(__file__).parent
D = P / 'source-cut-v1'
parser = argparse.ArgumentParser()
parser.add_argument('--review-json', type=Path, required=True)
parser.add_argument('--review-sha256', required=True)
args = parser.parse_args()
raw = args.review_json.read_bytes()
assert hashlib.sha256(raw).hexdigest() == args.review_sha256
review = json.loads(raw)
assert review['status'] == 'CLOSED_C0'
assert review['sequence_driver_sha256'] == '3e1ff32fb3f972f7ed141da242560920537f0be5fc1281bbcb24a946408ddc5b'
assert review['original_driver_sha256'] == 'f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209'
draft = json.loads((D / 'FORMAL_RELEASE_DRAFT.json').read_text(encoding='utf-8'))
draft['sequence_driver_review'] = {'path': str(args.review_json), 'sha256': args.review_sha256}
draft['status'] = 'RELEASED_SOURCE_REVIEWED_AFTER_INPUT_QUALIFIED'
controller = P / 'RUN_SEQUENTIAL_LEGS.py'
assert hashlib.sha256(controller.read_bytes()).hexdigest() == draft['sequence_driver_sha256']
spec = importlib.util.spec_from_file_location('formal_sequence_seal', controller)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
cut, scope, tools, run_id = module.qualify_sequence(module.load_dispatcher(), draft)
output = D / 'FORMAL_RELEASE.json'
data = (json.dumps(draft, indent=2) + '\n').encode('utf-8')
assert not output.exists()
output.write_bytes(data)
print(json.dumps({'release': str(output), 'sha256': hashlib.sha256(data).hexdigest(),
                  'source': cut, 'scope': scope, 'run_id': run_id}))
