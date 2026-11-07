"""Root independent AST/source disposition; no product imports or target actions."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
BASE = '31c5ab71d'
HEAD = '95832f053c9447cc15f29ab4bd228b69bc28102f'

def source(ref, path):
    return subprocess.check_output(['git', 'show', ref + ':' + path], cwd=ROOT)

def dump(node):
    return ast.dump(node, include_attributes=False)

def named(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))}

def assignments(tree):
    return {n.target.id: n.value for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}

path = 'scripts/linux_gate.py'
old = ast.parse(source(BASE, path).decode('utf-8'))
new = ast.parse(source(HEAD, path).decode('utf-8'))
on, nn = named(old), named(new)
changed = {n for n in on if dump(on[n]) != dump(nn[n])}
assert changed == {'root_role_clean_command', 'root_role_start_command', 'root_role_mkrun_command', '_root_role_initial_owner'}
assert set(nn) - set(on) == {'_root_role_native_namespaces'}
oa, na = assignments(old), assignments(new)
observer = ast.literal_eval(na['_ROOT_NATIVE_NAMESPACE_SOURCE'])
observer_tree = ast.parse(observer)
assert len(observer_tree.body) == 1 and observer_tree.body[0].name == '_native_namespace_view'

class RemoveSiteFlag(ast.NodeTransformer):
    def visit_Tuple(self, node):
        self.generic_visit(node)
        node.elts = [x for x in node.elts if not (isinstance(x, ast.Constant) and x.value == '-S')]
        return node

for name in ('root_role_clean_command', 'root_role_start_command', 'root_role_mkrun_command'):
    assert dump(RemoveSiteFlag().visit(copy.deepcopy(nn[name]))) == dump(on[name]), name

def namespace_expression(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == 'namespaces':
                    return value
    raise AssertionError('No namespace expression')

class RestoreObserverCall(ast.NodeTransformer):
    def __init__(self, replacement, name):
        self.replacement, self.name, self.count = replacement, name, 0
    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id == self.name:
            assert not node.args and not node.keywords
            self.count += 1
            return copy.deepcopy(self.replacement)
        return self.generic_visit(node)

restore = RestoreObserverCall(namespace_expression(on['_root_role_initial_owner']), '_root_role_native_namespaces')
assert dump(restore.visit(copy.deepcopy(nn['_root_role_initial_owner']))) == dump(on['_root_role_initial_owner'])
assert restore.count == 1
for name in ('_ROOT_ROLE_START', '_ROOT_ROLE_CLEAN'):
    expr = na[name]
    assert isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add)
    assert isinstance(expr.left, ast.Name) and expr.left.id == '_ROOT_NATIVE_NAMESPACE_SOURCE'
    old_body = ast.parse(ast.literal_eval(oa[name]))
    new_body = ast.parse(ast.literal_eval(expr.right))
    original_call = next(n for n in ast.walk(new_body) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == '_native_namespace_view')
    assert original_call is not None
    if name == '_ROOT_ROLE_START':
        replacement = namespace_expression(old_body)
    else:
        replacement = next(n.value for n in ast.walk(old_body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'namespaces' for t in n.targets))
    inverse = RestoreObserverCall(replacement, '_native_namespace_view')
    assert dump(inverse.visit(new_body)) == dump(old_body), name
    assert inverse.count == 1
    imports = {alias.name for node in ast.walk(observer_tree) if isinstance(node, ast.Import) for alias in node.names}
    assert imports == {'ctypes', 'errno', 'os', 're', 'stat'}
    compile(observer + ast.literal_eval(expr.right), '<root-independent-courier-review>', 'exec')
assert dump(oa['_ROOT_ROLE_MKRUN']) == dump(na['_ROOT_ROLE_MKRUN'])
assert source(BASE, 'tests/unit/scaffold/test_linux_gate.py') == source(HEAD, 'tests/unit/scaffold/test_linux_gate.py')
pins = {p: hashlib.sha256(source(HEAD, p)).hexdigest() for p in (
    path, 'tests/unit/scaffold/test_linux_gate_router.py', 'tests/unit/scaffold/test_linux_gate.py', 'tests/unit/scaffold/test_root_namespace_view.py')}
ready = json.loads((Q/'SOURCE_READY_WIP_REVIEW.json').read_text(encoding='utf-8'))
assert all(pins[p] == digest for p, digest in ready['pins'].items())
result = {
    'status': 'INTEGRATED_NAMESPACE_SOURCE_REVIEW_CLOSED_ZERO_FINDINGS',
    'reviewer': 'Root01a187fc / win-naji; independent of E11 author',
    'source_head': HEAD, 'base': BASE, 'sha256': pins,
    'independent_proofs': [
        'All original named nodes exact except four explicitly restored inverses; one new observer wrapper.',
        'All three command bodies recover exact original AST after removal of site-suppression flag only.',
        'Bootstrap and cleanup whole bodies recover exact original AST after one namespace expression substitution each.',
        'Candidate initial-owner whole body recovers exact original AST after one namespace expression substitution.',
        'Original staging courier and test_linux_gate whole file exact; new shared observer compiles inside both couriers.',
    ],
    'manual_review': [
        'Actual anchored procfs and nsfs device/inode observations are mandatory for pid/user/mnt; held and named identities rechecked.',
        'Optional time view records only all-three genuine lstat ENOENT or fully observed equal current/child namespace and parsed offsets. Partial, permission, replacement and malformed views refuse.',
        'No absent interface becomes CONFIG_TIME_NS, global clock, Root authority or caller readiness. Actual same Root/PID/start/boot validation remains outer and unchanged.',
        'All observer descriptors are attempted for retirement on every exit, close uncertainty refuses. Fixed stdlib import closure supports trusted -S commands.',
        'Original inherited 180-second timerfd3, process group/session, pidfd/reap, fence/prefix, no-live-owner-stop, physical custody/census and source-artifact authentication bodies are unchanged.',
        'New owner representation intentionally refuses incompatible old owners; original failed ownerless run is neither adopted nor retroactively approved.',
        'New tests are explicit metadata DATA controls plus native self observation; no Root or installed-role credit is attributed to them.'
    ],
    'requirements_remaining': 'Exact current ordinary and ARM affected qualification; new-source artifact binding; original installed purpose/strict cleanup; full required gate and complete PR integrated review/verified merge/release.',
    'native_released_by_this_review': False,
    'old_run_retirement_accepted': False,
    'phase_accepted': False,
}
out = Q/'ROOT_INTEGRATED_SOURCE_REVIEW_95832.json'
out.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest()}))
