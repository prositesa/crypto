from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/run-peer-cadence-eb460-x86'
HEAD = 'eb4605f3ddc86b61afabf722dcfcd20aa6fa632a'
P = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/peer-cadence-v1').resolve()
assert P.is_relative_to(R.resolve())
P = Path('\\\\?\\' + str(P))

def git(*args: str, cwd: Path = F) -> str:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd).decode('utf-8')

log = (P / 'ROOT_DEFAULT_PG.log').read_text(encoding='utf-8')
assert 'PREGATE GREEN (static)' in log and 'HEAD eb4605f3d' in log
assert git('rev-parse', 'HEAD').strip() == HEAD and git('status', '--porcelain') == ''
path = 'tests/unit/service/test_native_paper_peer_cadence.py'
tree = ast.parse((F / path).read_text(encoding='utf-8'))
assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in tree.body) == 5
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        arg = node.args[0]
        assert isinstance(arg, ast.Tuple)
        assert {n.value for n in arg.elts if isinstance(n, ast.Constant)} == {'topic', 'period_s', 'rows'}
label = 'DIAG-PEER-CADENCE-EB460-X86-A'
args = ['pytest', '--leg', 'A', '--label', label, '--', path]
tracked = git('ls-files', '-z').split('\0')
physical = {name: hashlib.sha256((F / name).read_bytes()).hexdigest() for name in tracked if name}
proof = {'head': HEAD, 'worktree': str(F), 'static_pg': 'OFFICIAL_DEFAULT_GREEN_NOT_FULL_TEST_GATE', 'command': args, 'grade': 'DIAGNOSTIC_NOT_QUALIFYING', 'new_controls': 'whole8; no fail-fast, skip or deselection', 'physical_before': physical, 'H3': 'Independent5567 actual97; current fixture carrier product intentionally exact5b, no fullqualification.'}
(P / 'ROOT_NEW8_PREFLIGHT.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: eb460 officialdefaultpregate89cf terminal STATIC GREEN/fullaffected set with nobaseoverride, sourcecleanheld. STARTONLY {label} WHOLE8new cadence controls actualx86Linux OWNdetachedfrozen run-peer-cadence-eb460-x86; originalLoopbackStreams+realSystemClock/socketall61, exactboundary/independenttopic/reconnect/no-catchup/oldoverrate controls. No product Source/runtime/grant substitute, original213assertions/product5bheld. OFFICIAL diagnostic NOTqualifying, firstPRIMARY retry waits actual8result; original52.8s PREP4RED and separateH3actual97 retained. SI9 actual8e96 setupGREEN/CLEAN only, RouteBnext. All5/6acceptance open.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
s = s.replace('official default PG running, new8+firstretry UNRUN.', 'official default PG STATIC GREEN, whole8new actualx86 diagnostic RUNNING; firstretry UNRUN.', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for command in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Start faithful peer cadence controls after default source pre-gate'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), label, '--diagnostic', *args], cwd=R, capture_output=True, text=True, encoding='utf-8')
(P / 'ROOT_NEW8_OUTER.stdout.log').write_text(run.stdout, encoding='utf-8')
(P / 'ROOT_NEW8_OUTER.stderr.log').write_text(run.stderr, encoding='utf-8')
after = {name: hashlib.sha256((F / name).read_bytes()).hexdigest() for name in tracked if name}
assert physical == after and git('rev-parse', 'HEAD').strip() == HEAD and git('status', '--porcelain') == ''
(P / 'ROOT_NEW8_PHYSICAL_AFTER.json').write_text(json.dumps({'head': HEAD, 'before_after_all_tracked_exact': True, 'physical_after': after}, indent=2) + '\n', encoding='utf-8')
print(run.stdout[-4000:] + run.stderr[-1000:])
raise SystemExit(run.returncode)
