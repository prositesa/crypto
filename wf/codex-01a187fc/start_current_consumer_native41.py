from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
U = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert U.is_relative_to(R.resolve())
U = Path('\\\\?\\' + str(U))
O = U / 'default-consumer-v1'
head = '1152f1128eb72c89386b805f06a1854b7f5bc1a5'
pg = (O / 'ROOT_CURRENT_DEFAULT_PG.stdout.log').read_text(encoding='utf-8')
line = next(s for s in pg.splitlines() if s.startswith('PREGATE-AFFECTED '))
affected = json.loads(line.removeprefix('PREGATE-AFFECTED '))
assert len(affected) >= 177 and 'tests/architecture' in affected and 'tests/hardening' in affected
assert 'PRE-GATE' in pg or 'pre-gate' in pg or 'GREEN' in pg
assert not (O / 'ROOT_CURRENT_DEFAULT_PG.stderr.log').read_text(encoding='utf-8')
F = R / '.claude/worktrees/run-current-consumer-1152-arm'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
assert not (F / '.cache/sync-router/manifest.json').exists()
gate = ast.parse((F / 'scripts/linux_gate.py').read_text(encoding='utf-8'))
constants = {n.target.id: n.value for n in gate.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
assert isinstance(constants['ROUTER_TEST_HOST'], ast.Constant) and constants['ROUTER_TEST_HOST'].value == 'root@172.31.0.3'
assert isinstance(constants['ROUTER_DEFAULT_PORT'], ast.Constant) and type(constants['ROUTER_DEFAULT_PORT'].value) is int and constants['ROUTER_DEFAULT_PORT'].value == 22
selectors = ['tests/unit/service/test_default_paper_bootstrap.py', 'tests/unit/service/test_native_paper_service.py::test_closed_service_consumer_origin_refuses_before_constructor_and_restores_real_owner']
manifest = json.loads((O / 'UNHEAD.json').read_text(encoding='utf-8'))
assert sum(row['cases'] for row in manifest['selectors']) == 41
for row in manifest['selectors']:
    file, function = row['selector'].split('::')
    tree = ast.parse((F / file).read_text(encoding='utf-8'))
    assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function for n in tree.body) == 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert 'request' not in {v.strip() for v in node.args[0].value.split(',')}
label = 'DIAG-DEFAULT-SERVICE41-1152-ARM-A'
command = ['router-pytest', '--leg', 'A', '--label', label, '--', *selectors]
tool = R / '_wf/claude-85437152/run_with_receipt.py'
tool_sha = hashlib.sha256(tool.read_bytes()).hexdigest()
proof = {'head': head, 'worktree': str(F), 'label': label, 'command': command, 'new_cases': 41, 'grade': 'FIRST_WHOLE_NEW_DEFAULT36_SERVICE5_NATIVE_DIAGNOSTIC_NOT_QUALIFYING', 'pg_affected_count': len(affected), 'pg_sha256': hashlib.sha256(pg.encode('utf-8')).hexdigest(), 'receipt_tool_sha256': tool_sha, 'not_replayed': 'Original34passes/genuineServiceG1RED NOT selected. Fundingraw/Domaincopy notconsumed. Actualconstructor reach/cancellation/lifetime/metadata only, no defaulttrading/fullphase acceptance.'}
(O / 'ROOT_NATIVE41_START.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ActualCURRENT1152 DEFAULTsharedpregate3da9 exit0/Sourceclean/toolheld/fullaffected{len(affected)}STATICGREEN, originalBase3283/nooverride. STARTONLY {label} wholeNEWdefault36+newService5=41, no-x/firstactualLinuxARM/OWNdetachedclean run-current-consumer-1152-arm, Rootliteralroot@172.31.0.3/int22/originalstrictCLEAN/OFFICIAL --diagnostic NOTqualifying. Source/inverse/currentdae cfg/H3/Funding12supplierdeps/selectorAST/reservednames qualified; old34PASS/genuineG1RED NOTreplayed. ONLY1Rootnative/max2ordinarytotal; RouteBuserwindow notopened, no .4/.5job. Thisprovesnew defaultbinding/constructorreach/metadata/coldcallback/lifetime controls onlyifactualpass, no defaultoperating/trade/recovery/fullphaseclaim. E11rawd16037newUNRUN underindependentfixedreview, RootDomaincopy currentpureHOST7+7mutantkills count2→1+6newstrictrefusal controls, cold18 stillUNRUN/freezeactive. Fullfinaltrain/affected/fullgates/integratedreview/verifiedmerge/release+deploy OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
s = s.replace('RootofficialCURRENTdefaultfullaffectedPG RUNNING; new36+5UNRUN', f'RootCURRENTdefaultPG STATICGREEN{len(affected)}, firstNEW41native.3 RUNNING; defaultoperatingunproved', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run first actual native default and service origin controls'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F), label, '--diagnostic', *command], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_NATIVE41_OUTER.stdout.log').write_text(run.stdout, encoding='utf-8')
(O / 'ROOT_NATIVE41_OUTER.stderr.log').write_text(run.stderr, encoding='utf-8')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == tool_sha
print(run.stdout[-5500:] + run.stderr[-1000:])
raise SystemExit(run.returncode)
