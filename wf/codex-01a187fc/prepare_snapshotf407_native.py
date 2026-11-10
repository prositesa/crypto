from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/local-snapshot-name-v1'
packet = json.loads((N / 'FROZEN_SOURCE_PACKET.json').read_bytes())
proof = json.loads((N / 'SOURCE_PROOF_FINAL.json').read_bytes())
review_raw = (N / 'RECON_LOCAL_SNAPSHOT_NAME_INTEGRATED_SOURCE_REVIEW.json').read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == 'c327a1e0e83dcf8bb39ed69932e09c6d1aa179a8ad56e3fefcbe5a6afa1d0b7e'
pg = json.loads((N / 'current-pregate/RESULT.json').read_bytes())
assert packet['head'] == pg['head'] == 'f40793de6c6c00f651ea9d349cb62be04cc7942d'
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
qualified_raw = (N / 'PRE-P56-SNAPSHOTF407-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(qualified_raw).hexdigest() == '8cc807eb34d235e3cab96e1f53f2a240f98bceb5b150e89c9054be80a85f9934'
assert proof['new_cases'] == 7 and sum(item['literal_cases'] for item in proof['new_selectors']) == 7
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
test = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'show', packet['head'] + ':tests/unit/scaffold/test_linux_gate.py'], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
module = ast.parse(test)
names = {node.name for node in module.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
selectors = [item['selector'] for item in proof['new_selectors']]
assert all(item.split('::')[1] in names for item in selectors)
out = N / 'native_new7_selectors.json'
raw = (json.dumps(selectors, indent=2) + '\n').encode('utf-8')
if out.exists():
    assert out.read_bytes() == raw
else:
    out.write_bytes(raw)
print('NEW7_SELECTOR_SHA', hashlib.sha256(raw).hexdigest())
print('Original81/wholeformal1923 retained; only new7 pending native; no test launched')
