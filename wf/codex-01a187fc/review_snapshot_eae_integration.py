from pathlib import Path
from datetime import datetime, timezone
import ast
import copy
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
OLD = 'f4883ec74d486bd263b0baf794dcdc3cd1556787'
HEAD = 'eae54604ba0a76d98cd2897780d19307d8a01311'
QUALIFIED = 'f40793de6c6c00f651ea9d349cb62be04cc7942d'
N = Path('\\\\?\\C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\native-execution-prerequisites-20261107\\native-contract-price-v1\\handler-invalidation-remedy-v1\\quality-copy-v1\\typed-copy-contributor-v1\\row-copy-v1\\schedule-preinvoke-v1\\stack-location-v1\\output-preserve-v1\\DIAG-PAPER-STACK0EAC-ARM-A\\fresh-annotations-v1\\schedule-phase-oracle-v1\\DIAG-PAPER-FRESH71D-ARM-A\\clone-fresh-v1\\nested-checked-copy-v1\\origin-remedy-v1\\snapshot-integration-v1')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout
def source(head, path):
    assert path in {'scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate.py'}
    return git('show', head + ':' + path)
raw = (N / 'SNAPSHOT_INTEGRATED_FROZEN.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'fc1d5553a1cdedd27f32ad79eebd51ab06ec2084c11b6ad18a3a20334624e470'
packet = json.loads(raw)
assert packet['head'] == HEAD and packet['tree'] == git('rev-parse', HEAD + '^{tree}').decode().strip()
paths = git('diff', '--name-only', OLD, HEAD).decode('utf-8').splitlines()
assert paths == ['AGENTS.md', 'docs/HANDOFF.md', 'scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate.py']
original = source(OLD, 'scripts/linux_gate.py').decode('utf-8')
integrated = source(HEAD, 'scripts/linux_gate.py').decode('utf-8')
qualified = source(QUALIFIED, 'scripts/linux_gate.py').decode('utf-8')
trees = [ast.parse(s) for s in (original, integrated, qualified)]
nodes = [next(n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == 'snapshot') for t in trees]
assert ast.dump(nodes[1], include_attributes=False) == ast.dump(nodes[2], include_attributes=False)
lines_old, lines_new = original.splitlines(keepends=True), integrated.splitlines(keepends=True)
inverse = ''.join(lines_new[:nodes[1].lineno-1] + lines_old[nodes[0].lineno-1:nodes[0].end_lineno] + lines_new[nodes[1].end_lineno:])
assert inverse == original
assert source(HEAD, 'tests/unit/scaffold/test_linux_gate.py') == source(QUALIFIED, 'tests/unit/scaffold/test_linux_gate.py')
original_parent = source(QUALIFIED + '^', 'scripts/linux_gate.py')
parent_tree = ast.parse(original_parent.decode('utf-8'))
inputs = {'snapshot_refusal', 'write_pack', '_InnerRun'}
for name in inputs:
    a = next(n for n in trees[0].body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name)
    b = next(n for n in parent_tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name)
    assert ast.dump(a, include_attributes=False) == ast.dump(b, include_attributes=False)
for name in {'SECRET_NAMES', 'SECRET_DIRS', 'PRUNED_DIRECTORIES'}:
    def binding(tree):
        return next(n for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name)
    assert ast.dump(binding(trees[0]), include_attributes=False) == ast.dump(binding(parent_tree), include_attributes=False)
assert git('ls-tree', HEAD, 'deploy/router/bootstrap.toml').split()[2] == b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
result = {'status': 'CLOSED0_SOURCE_INTEGRATION_ONLY', 'head': HEAD, 'tree': packet['tree'], 'reviewer': 'Root nonauthor integration review; retained SAME origin review104a and qualified PR171 reviewc327', 'created_utc': datetime.now(timezone.utc).isoformat(), 'packet_sha256': hashlib.sha256(raw).hexdigest(), 'source_delta': 'Only qualified snapshot function changes in runner; entire runner inverse literal matches f488. Whole test file exact f407. All other product/test blobs unchanged by exact four-name Git delta.', 'dependency_inputs': 'snapshot_refusal/write_pack/_InnerRun and SECRET_NAMES/SECRET_DIRS/PRUNED_DIRECTORIES AST exact qualified filter parent; unrelated serial/installed-metadata lineage preserved', 'review': 'Name refusal precedes file Path/stat/read; secret directory filtering precedes traversal. Tests exercise synthetic refused names/pre-touch failure/public parity. Existing source origin guards/ABI/candle consumers untouched.', 'protected_NAME': 'Git OID metadata only; no physical path/stat/read/hash', 'open_findings': [], 'runtime': 'Current integrated PG/full actual affected/native still required; original1923+skip/7 not relabeled as integrated passes; no readiness or phase acceptance'}
out = N / 'ROOT_SNAPSHOT_INTEGRATION_REVIEW.json'
assert not out.exists()
out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'sha256': hashlib.sha256(out.read_bytes()).hexdigest()}))
