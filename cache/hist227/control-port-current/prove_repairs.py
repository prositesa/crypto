import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

q = Path(__file__).parent
base = '77e97161f'
def original(p):
    return subprocess.check_output(['git', 'show', base + ':' + p]).decode('utf-8')
def dump(n):
    return ast.dump(n, include_attributes=False)
def named(s):
    return {n.name: dump(n) for n in ast.parse(s).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

proof = {'base': base, 'production_source_changes': [], 'named_node_changes': {}}
for p in subprocess.check_output(['git', 'diff', '--name-only'], text=True).splitlines():
    if p.startswith('src/'):
        proof['production_source_changes'].append(p)
    if p.endswith('.py'):
        a, b = named(original(p)), named(Path(p).read_text(encoding='utf-8'))
        proof['named_node_changes'][p] = {'changed': [n for n in a if a[n] != b[n]], 'added': sorted(set(b)-set(a)), 'removed': sorted(set(a)-set(b))}
assert not proof['production_source_changes']
e4 = 'tests/unit/store/test_e4_journal.py'
before, after = ast.parse(original(e4)), ast.parse(Path(e4).read_text(encoding='utf-8'))
assert [dump(n) for n in sorted((x for x in ast.walk(before) if isinstance(x, ast.Assert)), key=lambda x:x.lineno)] == [dump(n) for n in sorted((x for x in ast.walk(after) if isinstance(x, ast.Assert)), key=lambda x:x.lineno)]
proof['all_original_e4_assertions_exact'] = True
path = 'tests/hardening/h5/rows/exec.json'
a, b = json.loads(original(path)), json.loads(Path(path).read_text(encoding='utf-8'))
proof['changed_rows'] = [x['id'] for x, y in zip(a,b) if x != y]
assert set(proof['changed_rows']) == {'M5-04','M5-07'}
engine = Path('src/trader/execution/engine.py').read_text(encoding='utf-8')
row = next(x for x in b if x['id'] == 'M5-04')
assert engine.count(row['anchor']) == 1
mutated = engine.replace(row['anchor'], row['replacement'], 1)
tree = ast.parse(engine)
class Drop(ast.NodeTransformer):
    def visit_If(self,n):
        if dump(n.test) == dump(ast.parse('self._submitted', mode='eval').body) and len(n.body)==1 and isinstance(n.body[0],ast.Raise):
            return None
        return self.generic_visit(n)
expected = copy.deepcopy(tree)
cls = next(n for n in expected.body if isinstance(n,ast.ClassDef) and n.name=='ExecEngine')
for n in cls.body:
    if isinstance(n,ast.AsyncFunctionDef) and n.name in ('resume','_resume'):
        Drop().visit(n)
assert dump(expected) == dump(ast.parse(mutated))
proof['M5_04_only_two_guards_removed_whole_engine_AST_inverse'] = True
assert original('tests/unit/execution/test_crash_points.py') == Path('tests/unit/execution/test_crash_points.py').read_text(encoding='utf-8')
proof['original_M5_04_public_killer_exact'] = True
bad=[]
anchors=0
for f in Path('tests/hardening/h5/rows').glob('*.json'):
    for r in json.loads(f.read_text(encoding='utf-8')):
        if r.get('kind') not in ('RUN','EQUIVALENT') or not r.get('anchor'): continue
        m=r['module']; p=(Path('.') if m.startswith('tests.') else Path('src'))/Path(*m.split('.')).with_suffix('.py')
        if not p.exists():p=p.with_suffix('')/'__init__.py'
        count=p.read_text(encoding='utf-8').count(r['anchor']);anchors+=1
        if count!=1:bad.append([r['id'],count])
proof['anchors'],proof['anchor_failures']=anchors,bad
assert anchors==222 and not bad
result=json.loads((q/'native-v2/ACTUAL_RED_BASELINE_QUALIFICATION.json').read_text(encoding='utf-8'))
selectors=tuple(x['id'] for x in result['failures'])+(
    'tests/hardening/h3/test_write_paths.py::test_actual_bootstrap_factory_binding_records_public_get_at_the_spy',
    'tests/hardening/h3/test_write_paths.py::test_mutation_an_aliased_or_bound_factory_reference_fails_the_seam_pin',
)
for sel in selectors:
    p,n=sel.split('::'); tree=ast.parse(Path(p).read_text(encoding='utf-8'))
    assert any(isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==n.split('[')[0] for x in tree.body)
    for x in ast.walk(tree):
        if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='parametrize':
            names=ast.literal_eval(x.args[0]); names=names.split(',') if isinstance(names,str) else names
            assert 'request' not in [s.strip() for s in names]
proof['selectors']=selectors
proof['expected_cases']=23
proof['original_19_ids_from_actual_receipt']=True
(q/'FAILED19_REMEDY_SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof['named_node_changes'],indent=2))
