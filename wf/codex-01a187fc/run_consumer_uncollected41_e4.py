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
raw = (O / 'MH.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '6ca32a31f64d0b0eefac391bf66f5f29e703fa70647d92dbb0591c5af7dd7e24'
packet = json.loads(raw)
head = packet['head']
assert head == 'e4a994944b3004837c5858c3e22a58d47727ca4e' and packet['cases'] == 41
assert hashlib.sha256((O / packet['proof']).read_bytes()).hexdigest() == packet['proof_sha256']
assert hashlib.sha256((O / packet['all_tracked_manifest']).read_bytes()).hexdigest() == packet['all_tracked_manifest_sha256']
F = R / '.claude/worktrees/run-current-consumer-e4a9-arm'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
tool = R / '_wf/claude-85437152/pregate.py'
digest = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest
pg = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F)], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_E4_CURRENT_PG.stdout.log').write_text(pg.stdout, encoding='utf-8')
(O / 'ROOT_E4_CURRENT_PG.stderr.log').write_text(pg.stderr, encoding='utf-8')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest
if pg.returncode:
    print((pg.stdout + pg.stderr)[-4000:])
    raise SystemExit(pg.returncode)
affected = json.loads(next(line.removeprefix('PREGATE-AFFECTED ') for line in pg.stdout.splitlines() if line.startswith('PREGATE-AFFECTED ')))
assert len(affected) >= 177
for row in packet['selectors']:
    file, name = row['selector'].split('::')
    tree = ast.parse((F / file).read_text(encoding='utf-8'))
    assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in tree.body) == 1
assert not (F / '.cache/sync-router/manifest.json').exists()
gate = ast.parse((F / 'scripts/linux_gate.py').read_text(encoding='utf-8'))
constants = {n.target.id: n.value for n in gate.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
assert isinstance(constants['ROUTER_TEST_HOST'], ast.Constant) and constants['ROUTER_TEST_HOST'].value == 'root@172.31.0.3'
assert isinstance(constants['ROUTER_DEFAULT_PORT'], ast.Constant) and type(constants['ROUTER_DEFAULT_PORT'].value) is int and constants['ROUTER_DEFAULT_PORT'].value == 22
label = 'DIAG-DEFAULT-SERVICE41-E4A9-ARM-A'
command = ['router-pytest', '--leg', 'A', '--label', label, '--', 'tests/unit/service/test_default_paper_bootstrap.py', 'tests/unit/service/test_native_paper_service.py::test_closed_service_consumer_origin_refuses_before_constructor_and_restores_real_owner']
start = {'head': head, 'worktree': str(F), 'label': label, 'command': command, 'pg_affected': len(affected), 'grade': 'UNcollected41_AFTER_EXACT_TWO_ASSIGNMENT_REPAIR_NOT_QUALIFYING', 'prior_failure': '1152collect1/CLEAN,0executed retained; no41GREENreplay, original34Servicepasses andgenuineG1RED notselected', 'source': 'AllotherSource/tests exact1152, two sentinels shareoriginaldefiner marker, originalABI/guardcomparisons held; HOSTpositivepureimport/source154 held; stillnotdefaultoperation/trading/phaseacceptance.'}
(O / 'ROOT_E4_NATIVE41_START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/UID/RECON/E11/CLAUDE: e4a99494 TWOassignmentsharedmarkerfix frozenCLEAN/pushed/wholeASTinverse1152/allotherSource-tests exact; originalsupportedHOSTpureimportpositive+154Sourceheld, no lazyannotation waiver. CurrentofficialDEFAULTshared3da9 affected{len(affected)}STATICGREEN/sourceheld. STARTONLY {label} OWNdetachedclean run-current-consumer-e4a9-arm/strictoriginalroot.3/int22 --diagnostic, SAMEpreviouslyUNcollected41 only/no-x, old1152collectionREDretained0executed, no old34/genuineG1RED replay. Literalselectors41/originalsource/pins/sourceABI/dependencyinputs qualified, notwholegate/defaultPAPERoperating/fullphasepermission. Only1Rootnative/max2ordinarytotal, RouteBexclusivewindow notopened. Rootcopye7PG completedSTATICGREEN butreviewFieldbeforegetter issuecaughtBEFOREnative; narrowFieldclassMRO/surfaces+new6coldfixedsuccessor freezing, e7neveraccepted/nativeUNRUN. E11 latest0b1 counterpart/sharedrunner40UNRUN samebatchreviewnext, no productscopeoverlap. Full5/6stillOPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
s = s.replace('UIDmeasuredclasssurface diagnosis active; defaultoperatingunproved', 'UIDexactsharedmarkerfixe4+currentPGSTATICGREEN; originaluncollected41native.3 RUNNING, defaultoperatingunproved', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run previously uncollected native controls after exact marker repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), label, '--diagnostic', *command], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_E4_NATIVE41_OUTER.stdout.log').write_text(run.stdout, encoding='utf-8')
(O / 'ROOT_E4_NATIVE41_OUTER.stderr.log').write_text(run.stderr, encoding='utf-8')
print(run.stdout[-5000:] + run.stderr[-1000:])
raise SystemExit(run.returncode)
