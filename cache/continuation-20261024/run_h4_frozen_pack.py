from pathlib import Path
import hashlib
import json
import subprocess
import sys

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
label = sys.argv[1]
assert label in {'OWN20-0431127', 'R10-0431127', 'R9-0431127', 'REMAINING-0431127', 'R9-041-BOUNDARY', 'SMALL-CONTRACTS-CEF', 'R11-57-CEF', 'R0-R8-169-CEF', 'R11-165-CEF'}
bundle = cache / 'h4-execution/bundles' / label
bundle_raw = (bundle / 'bundle.json').read_bytes()
bundle_pin = hashlib.sha256(bundle_raw).hexdigest()
review = json.loads((bundle / 'root-frozen-review.json').read_bytes())
assert review['bundle_sha256'] == bundle_pin and review['release'] == 'BOUNDED_H4_PACK'
run = cache / 'h4-execution/runs' / label
assert not run.exists()
launch = cache / 'h4-execution/launchers'
launch.mkdir(exist_ok=True)
log = launch / (label + '.log')
assert not log.exists()
command = [sys.executable, '-I', str(bundle / 'host.py'), 'run', '--bundle', str(bundle),
           '--bundle-sha256', bundle_pin, '--run-dir', str(run),
           '--per-test-timeout', '300', '--pack-timeout', '7200']
with log.open('w', encoding='utf-8') as handle:
    process = subprocess.Popen(command, cwd=cache.parents[1], stdout=handle, stderr=subprocess.STDOUT)
    (launch / (label + '-process.json')).write_text(json.dumps({'pid': process.pid, 'bundle_sha256': bundle_pin,
            'command': command, 'source_head': json.loads(bundle_raw)['source_head']}, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'label': label, 'pid': process.pid, 'bundle_sha256': bundle_pin}), flush=True)
    code = process.wait()
result = {'label': label, 'exit': code, 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest()}
if (run / 'results.json').exists():
    native = json.loads((run / 'results.json').read_bytes())
    result.update(source_head=native['source_head'], status=native['status'], summary=native['summary'],
                  source_unchanged=native['source_unchanged'], private_fully_restored=native['private_fully_restored'],
                  completed_selected_rows=native['completed_selected_rows'],
                  trials=[{'id': row['id'], 'status': row['status']} for row in native['results']])
(launch / (label + '-result.json')).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result), flush=True)
raise SystemExit(code)
