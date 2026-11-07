import ast
import hashlib
import json
from pathlib import Path
import subprocess

w = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1')
short = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/query-h1')
assert not short.exists()
def git(*args):
    return subprocess.check_output(['git', '-C', str(w), *args])
assert git('rev-parse', 'HEAD').decode().strip() == 'd6dc7bc9c48623dbc7c449dc8eae9ee572d73826'
assert not git('status', '--porcelain')
assert hashlib.sha256((w/'src/trader/execution/oms.py').read_bytes()).hexdigest() == '0fcb653d3a2275fbdc420be07f9d01ab39afb0014562c44d9347ca7d28918464'
old = '516f62fc7'
changed = git('diff', '--name-only', old, 'HEAD').decode().splitlines()
hardening_files = sorted(p.relative_to(w).as_posix() for p in (w/'tests/hardening').rglob('test_*.py'))
assert len(hardening_files) == 34, len(hardening_files)
for rel in hardening_files:
    tree = ast.parse((w/rel).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
            names = ast.literal_eval(node.args[0])
            if isinstance(names, str):
                names = names.split(',')
            assert 'request' not in [n.strip() for n in names]
anchors = {}
for catalogue in (w/'tests/hardening/h5/rows').glob('*.json'):
    for row in json.loads(catalogue.read_text(encoding='utf-8')):
        if row.get('kind') not in ('RUN', 'EQUIVALENT'):
            continue
        rel = row['module'].replace('.', '/')+'.py'
        source = w/'src'/rel
        if not source.is_file():
            source = w/rel
        assert source.is_file(), (row['id'], rel)
        count = source.read_text(encoding='utf-8').count(row['anchor'])
        assert count == 1, (row['id'], count)
        anchors[row['id']] = count
assert len(anchors) == 222
runner = ast.parse((w/'scripts/linux_gate.py').read_text(encoding='utf-8'))
constants = {n.target.id: ast.literal_eval(n.value) for n in runner.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id in ('PYTEST_TIMEOUT_S','ARM64_TIMEOUT_S','SLOT_WAIT_S')}
assert constants == {'PYTEST_TIMEOUT_S':21600,'ARM64_TIMEOUT_S':21600,'SLOT_WAIT_S':21600}
inputs = [p for p in git('ls-files').decode().splitlines() if p in ('pyproject.toml', 'AGENTS.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md') or 'lock' in Path(p).name.lower() or p.endswith('scope.py') or p.endswith('scope_brain.py') or p.endswith('scope_sb.py') or p.endswith('keys.py') or p.endswith('defaults.py')]
proof = {'source_head': git('rev-parse', 'HEAD').decode().strip(), 'effective_plan_sha256': hashlib.sha256(Path('C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md').read_bytes()).hexdigest(), 'old_reviewed_control_source': old, 'changed_inputs_since_control_review': changed, 'hardening_modules_closed': hardening_files, 'all222_RUN_EQUIVALENT_anchors_exact_once': anchors, 'guard_control_baselines_reused_not_whole_green': ['77e9 1305P19F', '516f affected23', 'Guard original9 +fixture27 +remedy7'], 'reason_for_current_whole_baseline': 'Current native query/report/Guard/OMS package dependencies differ from the previously executed pre-move source. This is the required actual H1-H5 before existing OMS algorithm extraction, not a replay of unchanged component cohorts.', 'config_package_grant_doc_lock_pins': {p: hashlib.sha256((w/p).read_bytes()).hexdigest() for p in inputs}, 'source_unchanged_before_freeze': True, 'native_unrun': True}
(q/'PREMOVE_INPUT_QUALIFICATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
s = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/control-port-current/prepare_native_v2.py').read_text(encoding='utf-8')
s = s.replace("q = Path(__file__).parent / 'native-v2'", 'q = Path('+repr(str(short))+')')
s = s.replace('P5-CONTROL-PORT-77E9-H1H5-X86', 'P5-QUERY-PREMOVE-D6DC-H1H5-X86')
target = q/'prepare_premove_generated.py'
target.write_text(s,encoding='utf-8')
compile(s,str(target),'exec')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(target)],cwd=w,check=True)
(q/'PREMOVE_NATIVE_LOCATION.json').write_text(json.dumps({'execution':str(short),'preparer':str(target),'source':proof['source_head'],'scope':'whole tests/hardening current34 modules; no product extraction yet'},indent=2)+'\n',encoding='utf-8')
print('Current input/222 anchors/literal34/registered6h preflight PASS')
