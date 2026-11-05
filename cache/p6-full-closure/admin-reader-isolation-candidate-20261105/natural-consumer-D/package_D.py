"""Cache-only source freeze/static checks; never import project or run tests."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import os
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
base = out.parent
python = str(root / '.venv/Scripts/python.exe')
names = ['src/trader/store/repos/admin.py', 'src/trader/sys/service/admin_reads.py', 'tests/unit/service/test_admin_read_isolation.py']
parents = {'src/trader/store/connection.py': 'codex/p5-reader-abort-snapshot', 'src/trader/store/audit_db.py': 'codex/p5-audit-cooperative-abort', 'src/trader/store/reader_thread.py': 'codex/p5-writer-read-worker', 'src/trader/store/writer_thread.py': 'codex/p5-writer-read-worker'}
def git(*args):
    return subprocess.check_output(['git', *args], cwd=root)
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
pins = {}
for rel, branch in parents.items():
    commit = git('rev-parse', branch).decode().strip()
    raw = git('show', commit + ':' + rel)
    p = out / 'parent-inputs' / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    pins[rel] = {'commit': commit, 'sha256': sha(raw)}
assert pins['src/trader/store/connection.py']['sha256'].startswith('683558')
assert pins['src/trader/store/audit_db.py']['sha256'].startswith('6371')
assert pins['src/trader/store/reader_thread.py']['sha256'].startswith('2f18')
assert pins['src/trader/store/writer_thread.py']['sha256'].startswith('e0ea')
test = (out / 'files' / names[-1]).read_bytes()
assert sha(test) == '6b84764200a7e21fd08311481dc5e83037a3115dfafa45df0ea7f1a36ae5762a'
assert test == (base / 'preserved-frozen-V3-natural-producers' / names[-1]).read_bytes()
proof = {'whole265_byte_exact': True, 'tests': []}
tree = ast.parse(test.decode('utf-8'))
for n in tree.body:
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_'):
        count = 1
        for d in n.decorator_list:
            if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == 'parametrize':
                assert isinstance(d.args[0], ast.Constant)
                assert 'request' not in [s.strip() for s in d.args[0].value.split(',')]
                count *= len(ast.literal_eval(d.args[1]))
        proof['tests'].append({'selector': names[-1] + '::' + n.name, 'cases': count})
old_service = ast.parse((root / names[1]).read_text(encoding='utf-8'))
new_service = ast.parse((out / 'files' / names[1]).read_text(encoding='utf-8'))
def strip_ctor(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef) and n.name == 'StoreAdminReads':
            n.body = [m for m in n.body if not isinstance(m, ast.FunctionDef) or m.name != '__init__']
    return ast.dump(tree, include_attributes=False)
assert strip_ctor(old_service) == strip_ctor(new_service)
proof['service_all_except_constructor_AST_exact'] = True
class StripIsolation(ast.NodeTransformer):
    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        if node.name == 'read':
            node.args.args = node.args.args[:1]
            node.args.args[0].annotation = ast.Name(id='WriterConnection', ctx=ast.Load())
        return node
    def visit_Expr(self, node):
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == 'check':
            return None
        return self.generic_visit(node)
    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == 'AuditLog':
            node.keywords = [k for k in node.keywords if k.arg != 'abort_check']
        if isinstance(node.func, ast.Attribute) and node.func.attr == 'read_snapshot':
            node.func.attr = 'run'
            node.keywords = []
        return node
    def visit_Attribute(self, node):
        self.generic_visit(node)
        if isinstance(node.value, ast.Name) and node.value.id == 'self' and node.attr == '_clock':
            return ast.Attribute(value=ast.Attribute(value=ast.Name(id='self', ctx=ast.Load()), attr='owner', ctx=ast.Load()), attr='clock', ctx=ast.Load())
        return node
old_admin = ast.parse((root / names[0]).read_text(encoding='utf-8'))
new_admin = StripIsolation().visit(ast.parse((out / 'files' / names[0]).read_text(encoding='utf-8')))
def methods(tree):
    return {n.name: ast.dump(n, include_attributes=False) for c in tree.body if isinstance(c, ast.ClassDef) and c.name == 'AdminReadRepository' for n in c.body if isinstance(n, ast.AsyncFunctionDef)}
assert methods(old_admin) == methods(new_admin)
proof['all_three_original_methods_AST_exact_after_only_explicit_isolation_normalization'] = True
results = []
for rel in names:
    for mode in [('check',), ('format', '--check')]:
        argv = [python, '-I', '-m', 'ruff', *mode, '--no-cache', '--config', str(root / 'pyproject.toml'), '--stdin-filename', str(root / rel), '-']
        p = subprocess.run(argv, input=(out / 'files' / rel).read_bytes(), capture_output=True)
        results.append({'path': rel, 'mode': mode, 'exit': p.returncode, 'output': (p.stdout+p.stderr).decode('utf-8')})
(out / 'ruff.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
assert all(r['exit'] == 0 for r in results)
env = dict(os.environ)
env['MYPYPATH'] = str(root / 'src') + ';' + str(root)
argv = [python, '-I', '-m', 'mypy', '--strict', '--explicit-package-bases', '--no-incremental', '--config-file', str(root / 'pyproject.toml'), '--cache-dir', str(out / 'mypy-cache')]
for rel in parents:
    argv += ['--shadow-file', str(root / rel), str(out / 'parent-inputs' / rel)]
for rel in names:
    argv += ['--shadow-file', str(root / rel), str(out / 'files' / rel)]
argv += [str(root / rel) for rel in names[:-1]] + [str(out / 'files' / names[-1])]
p = subprocess.run(argv, cwd=root, env=env, capture_output=True)
(out / 'mypy.log').write_bytes(p.stdout+p.stderr)
(out / 'mypy.json').write_text(json.dumps({'argv': argv, 'exit': p.returncode}, indent=2), encoding='utf-8')
assert p.returncode == 0, (p.stdout+p.stderr).decode('utf-8')
total = 0
diff = []
source = {}
for rel in names:
    exists = (root / rel).exists()
    raw = (root / rel).read_bytes() if exists else b''
    original = out / 'originals' / rel
    original.parent.mkdir(parents=True, exist_ok=True)
    original.write_bytes(raw)
    candidate = out / 'files' / rel
    p = subprocess.run(['git','diff','--no-index','--numstat','--',str(original),str(candidate)], capture_output=True)
    assert p.returncode in (0,1)
    a,d = map(int,p.stdout.decode().split('\t')[:2]) if p.stdout else (0,0)
    total += a+d
    source[rel] = {'base_sha256': sha(raw), 'sha256': sha(candidate.read_bytes()), 'added':a,'deleted':d}
    diff.extend(difflib.unified_diff(raw.decode('utf-8').splitlines(True),candidate.read_text(encoding='utf-8').splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
(out / 'candidate.patch').write_text(''.join(diff), encoding='utf-8')
(out / 'AST-proof.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
packet = {'status':'CACHE_SOURCE_STATIC_READY_NATIVE_UNRUN_PARENTS_UNMERGED', 'main_CAS':git('rev-parse','HEAD').decode().strip(), 'claim':'b3a3a148e6858ab721bf5e76d7f4c15bed3a07cc contained by origin/main', 'source':source,'parents':pins,'source_whole_test_add_delete':total,'coordination_not_yet_adopted_or_measured':True,'test_cases':sum(t['cases'] for t in proof['tests']),'native':'UNRUN by author; Root owns all native scheduling','limits':['Final acceptance waits A/B/C accepted merges and qualified composition/gates/integrated review.','Sync close joins can block; kernel IO and huge single JSON operation do not have hardwall proof.','Original direct AdminReadRepository fixtures missing new explicit timeout and old blocked-writer fixture are preserved; need separate precise disposition before modification.','No fake missing-API baseline; first baseline is actual A/B/C with OLD admin production factory plus whole new test.'],'baseline':proof['tests'][0]['selector'],'remedy_selectors':proof['tests'],'governance':'GOV-SCOPE-01 withdraws unsupported universal Git PR cap only; actual self-update bundle limits unchanged.'}
(out / 'SOURCE_READY.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
print(json.dumps({'READY_sha256':sha((out/'SOURCE_READY.json').read_bytes()),'total':total,'cases':packet['test_cases']}))
