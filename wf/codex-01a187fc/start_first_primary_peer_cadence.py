from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/run-first-primary-eb460-x86'
OLD = R / '.claude/worktrees/run-peer-cadence-eb460-x86'
HEAD = 'eb4605f3ddc86b61afabf722dcfcd20aa6fa632a'
P = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/peer-cadence-v1').resolve()
assert P.is_relative_to(R.resolve())
P = Path('\\\\?\\' + str(P))
receipts = R / '.cache/integration/receipts'
oldlabel = 'DIAG-PEER-CADENCE-EB460-X86-A'
receipt = json.loads((receipts / (oldlabel + '.json')).read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
assert receipt['before']['head'] == HEAD == receipt['after']['head']
rawdir = OLD / '.cache/linux-gate' / oldlabel / 'run-0001'
summary = json.loads((rawdir / 'summary.json').read_text(encoding='utf-8'))
report = summary['steps']['pytest-A']['report']
assert report['outcomes'] == {'passed': 8} and report['exit_status'] == 0
assert not report['deselected'] and not report['skips'] and not report['failures']
assert json.loads((P / 'ROOT_NEW8_PHYSICAL_AFTER.json').read_text(encoding='utf-8'))['before_after_all_tracked_exact']
for name, suffix in [('pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json')]:
    raw = (rawdir / name).read_bytes()
    dst = receipts / (oldlabel + suffix)
    if dst.exists():
        assert dst.read_bytes() == raw
    else:
        dst.write_bytes(raw)
(P / 'ROOT_ACTUAL_NEW8_RESULT.json').write_text(json.dumps({'grade': 'ACTUAL_X86_WHOLE8_PEER_CONTROLS_PASS_CLEAN_NOT_QUALIFYING', 'head': HEAD, 'passed': 8, 'real_original_peer_clock_and_sockets': True, 'scope': 'Fixture cadence DATA only; allproductexact5b; original213oracles held', 'primary_retry': 'UNRUN_AT_THIS_CHECKPOINT', 'phase_acceptance': False, 'raw_sha256': hashlib.sha256((rawdir / 'pytest-A.log').read_bytes()).hexdigest(), 'receipt_sha256': hashlib.sha256((receipts / (oldlabel + '.json')).read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
si9path = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/RECON_ACTUAL_SI9_ADV12_8E96_RESULT.json'
si9raw = si9path.read_bytes()
assert hashlib.sha256(si9raw).hexdigest() == '57b64a1d55694a627143b278fabe54f90578b4381571cbf949ba6f86dc6198cc'
si9 = json.loads(si9raw)
assert si9['wrapper_exit'] == 0 and si9['complete'] and si9['physical_evidence']['namespace_removed']
assert si9['not_accepted']['phase'] is False and si9['not_accepted']['slot_or_initialization'] is False

def git(*args: str, cwd: Path = R) -> str:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd).decode('utf-8')

assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert git('status', '--porcelain', cwd=F) == ''
path = 'tests/unit/service/test_native_paper_primary_observed.py'
name = 'test_actual_manual_primary_new_receptions_publish_scalar_full_and_retain_effect_debt'
tree = ast.parse((F / path).read_text(encoding='utf-8'))
assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in tree.body) == 1
label = 'DIAG-PRIMARY-FIRST-EB460-X86-A'
args = ['pytest', '--leg', 'A', '--label', label, '--', '-x', path + '::' + name]
proof = {'head': HEAD, 'worktree': str(F), 'command': args, 'source': 'Only faithful peer cadence changes vs frozen5b; H3/fcb/quality/product/observer proposal NOT composed, single-variable causal retry.', 'preflight': 'Officialdefault89cf/full175STATICGREEN plusactualwhole8newcontrolsPASS/CLEAN; originalfailed5brawheld.', 'grade': 'DIAGNOSTIC_NOT_QUALIFYING', 'native_frontier_unchanged': True, 'actual_missing': 'Default PAPER production factory/real Dataadapters, MARKET/effectreceiver/nonemptyS9, final fullgates/review/merge/release/deploy.'}
(P / 'ROOT_FIRST_RETRY_PREFLIGHT.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {oldlabel} WHOLE8PASS13.37s/CLEAN/physicalall2553beforeafterheld, real originalserver/thread/control/socket/SystemClock all61 complete/top5s/mark1s/untoucheddepth proved. No deselect/skip/failure, raw+RESULT+receipt archived; diagnosticfixtureonly, not productionthroughput/fullqualification. STARTONLY {label} same ORIGINAL firstnewPRIMARY selector in OWNdetachedclean run-first-primary-eb460-x86, singlevariable peer cadence vsactual5bPREP4RED; allproduct5b unchanged/noH3-fcb-quality-or-observer mixture/no budgetrelaxation. Actualsourceclassifiernewcode maystillunreached; actualresultdecides. SI9 native8e96 fullarchive/result57b64a1d receivedverified: exact7observations/3stepsexit0/29functions53assertionsnot53tests/namespacegone; RouteA SETUP only, RouteBactualinit/image remainsClaude. Service UIDread-onlyreview identified borrowed Hub/stream cleanup ordering before Clock/Runtime release plus defining-holder fences; E11 fixing beforefreeze, no tests/readinessclaim. Full5/6OPEN.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
s = s.replace('official default PG STATIC GREEN, whole8new actualx86 diagnostic RUNNING; firstretry UNRUN.', 'official default PG175STATIC GREEN; whole8new actualx86 PASS/CLEAN; firstPRIMARY single-variable retry RUNNING.', 1)
s = s.replace('raw archive underway.', 'complete raw/report/census/source/receipt archive57b64a1d verified; all7component observations exact, 3steps exit0.', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for command in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual peer controls and run first PRIMARY with faithful feed'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), label, '--diagnostic', *args], cwd=R, capture_output=True, text=True, encoding='utf-8')
(P / 'ROOT_FIRST_RETRY_OUTER.stdout.log').write_text(run.stdout, encoding='utf-8')
(P / 'ROOT_FIRST_RETRY_OUTER.stderr.log').write_text(run.stderr, encoding='utf-8')
print(run.stdout[-4500:] + run.stderr[-1000:])
raise SystemExit(run.returncode)
