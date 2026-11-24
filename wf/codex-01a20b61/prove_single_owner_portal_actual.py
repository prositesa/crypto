"""Expected-head proof of two owned paths and full inverse preservation, no runtime."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
I = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/portal-single-owner-v2'
O = I.parent / 'portal-actual-adoption-v1'
parser = argparse.ArgumentParser()
parser.add_argument('--repo', type=Path, required=True)
parser.add_argument('--head', required=True)
args = parser.parse_args()
R = args.repo
H = '094bb59116130a7d53c606bc67415e689aac84be'
P = 'scripts/linux_default_ca_control.py'
T = 'tests/unit/scaffold/test_default_ca_library_copy.py'
git = lambda *argv: subprocess.check_output(['git', '-C', str(R), *argv])
sha = lambda data: hashlib.sha256(data).hexdigest()
assert R.resolve() == (C / '.claude/worktrees/p6-scaffold-reconcile-01a20b61').resolve()
assert args.head == H and git('rev-parse', 'HEAD').decode().strip() == H
adoption = json.loads((O / 'ADOPTION.json').read_bytes())
docs = json.loads((O / 'DOCUMENTATION.json').read_bytes())
static = json.loads((O / 'STATIC.json').read_bytes())
assert all(row['exit_code'] == 0 for row in static['results'])
for name in (P, T):
    assert (R / name).read_bytes() == (I / 'source' / name).read_bytes()
    assert sha((R / name).read_bytes()) == adoption['files'][name]
old = ast.parse(git('show', H + ':' + P))
new = ast.parse((R / P).read_bytes())
owner = next(node for node in old.body if isinstance(node, ast.ClassDef) and node.name == 'NativeDefaultLayout')
create = next(node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == 'create')
loop = next(node for node in create.body if isinstance(node, ast.For) and isinstance(node.target, ast.Tuple) and [getattr(name, 'id', None) for name in node.target.elts] == ['name', 'source_name'])
assert isinstance(loop.iter, ast.Tuple)
assert ast.literal_eval(loop.iter) == (('portal_tls.py', 'deploy/router/portal_tls.py'), ('native_default_ca.py', 'scripts/native_default_ca.py'))
loop.iter.elts = loop.iter.elts[1:]
assert ast.dump(old) == ast.dump(new)
for name, pin in adoption['existing_four_held'].items():
    assert sha((R / name).read_bytes()) == pin == sha(git('show', H + ':' + name))
for name, details in docs.items():
    after = (R / name).read_bytes()
    before = git('show', H + ':' + name)
    assert sha(before) == details['before_sha256'] and sha(after) == details['after_sha256']
    assert after.replace(details['inserted_text'].encode(), b'', 1) == before
changed = set(git('diff', '--name-only', H).decode().splitlines())
untracked = set(git('ls-files', '--others', '--exclude-standard').decode().splitlines())
assert changed | untracked == {P, T, *docs}
assert changed <= {P, T, *docs} and untracked <= {T}
record = {'status': 'ACTUAL_BOUNDED_TWO_STATIC_GREEN_RUNTIME_UNRUN', 'expected_head': H, 'claim': adoption['root_claim'], 'root_post_claim_sync': adoption['post_claim_sync'], 'files': adoption['files'], 'all_remaining_production_AST_guards_deadlines_held': True, 'native_default_ca_extra_held': True, 'existing_four_source_paths_byte_held': adoption['existing_four_held'], 'all_other_tracked_source_paths_byte_held': True, 'all_old_documentation_bytes_held': True, 'documentation': {name: details['after_sha256'] for name, details in docs.items()}, 'static_sha256': sha((O / 'STATIC.json').read_bytes()), 'static': 'Actual real-path Ruff/check2/format2 and normal strict Mypy2 GREEN', 'runtime_tests_DIAG_Docker_native_SSH_product_imports': 'UNRUN', 'root_layout_or_phase_acceptance_claim': False, 'same_integrated_successor_review': 'PENDING_ROOT_ASSIGNMENT'}
raw = (json.dumps(record, indent=2, sort_keys=True) + '\n').encode()
p = O / 'ACTUAL-SOURCE-GUARD.json'
if p.exists():
    assert p.read_bytes() == raw
else:
    p.write_bytes(raw)
print(json.dumps({'status': record['status'], 'guard_sha256': sha(raw)}))
