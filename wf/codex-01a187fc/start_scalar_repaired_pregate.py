from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/run-paper-scalar-repaired-pg'
head = '5b3389133dedcf3ad8aad7d08eedd6470a876520'
q = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert q.is_relative_to(R.resolve())
q = Path('\\\\?\\' + str(q))
packet = (q / 'REPAIRED_UNION_CHECKPOINT.json').read_bytes()
assert hashlib.sha256(packet).hexdigest() == '561aaba349832250b99d10418eadac7618c6027b5ea99fc028c6337f93f6a978'
assert json.loads(packet)['head'] == head
tool = R / '_wf/claude-85437152/pregate.py'
tool_sha = hashlib.sha256(tool.read_bytes()).hexdigest()
assert tool_sha == '89cf17391b5eeea56fe4048ea70eb0e6573f6a5931ac1d6677b5d24cafa6da3b'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
file = 'tests/unit/service/test_native_paper_primary_observed.py'
tree = ast.parse((F / file).read_text(encoding='utf-8'))
selector = 'test_actual_manual_primary_new_receptions_publish_scalar_full_and_retain_effect_debt'
assert len([n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == selector]) == 1
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        arg = node.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            assert 'request' not in {v.strip() for v in arg.value.split(',')}
        elif isinstance(arg, (ast.Tuple, ast.List)):
            assert not any(isinstance(v, ast.Constant) and v.value == 'request' for v in arg.elts)
proof = {'grade': 'SOURCE_STATIC_PREFLIGHT_START_ONLY', 'head': head, 'worktree': str(F),
         'tool_sha256': tool_sha, 'base': 'OFFICIAL_DEFAULT_MERGE_BASE_NO_OVERRIDE',
         'only_planned_first_diagnostic_selector': file + '::' + selector,
         'all_new_cases_unrun': True, 'actual_H3_funding_debt': 'Root precise source repair separate; no full qualification/phase ready.'}
(q / 'ROOT_REPAIRED_PG_PREFLIGHT.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Corrected coherent union5b3389133dedcf3ad8aad7d08eedd6470a876520 received/Root exact four-node fix read. Native field-preserving projection +independent G/P joins match precise leases; supplier tree/inverses/guard35+new8/pin2/full61 held. START ONLY ONE official default pregate89cf from OWN clean detached {str(F).replace(chr(92), "/")}, no arbitrary base/delta override. No tests launched yet; new12 and oldgenuinefirst remain UNRUN. After actual static readiness, ONE first new real PRIMARY development diagnostic may measure changed unrun code before expensivewholegates; current actual H3 funding failure remains explicit Root source debt, no fullqualification or phaseREADY. Startup NEWmodule source lease E11 +Root original consumer nodes, H3 two-file source Root, UID MARKETHOOK readonly contract remain disjoint.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Start corrected coherent PAPER source pre-gate'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F)], cwd=R, capture_output=True, encoding='utf-8')
(q / 'ROOT_REPAIRED_PG.log').write_text(run.stdout + run.stderr, encoding='utf-8')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == tool_sha
print((run.stdout + run.stderr)[-4500:])
raise SystemExit(run.returncode)
