from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/transitive-existing-inputs-v1/repair-v1'
READY = BASE / 'author-ready-v1/READY.json'
EXPORT = ROOT / '.cache/p6-coretrans2'
TOOL = ROOT / '.cache/p6-full-closure/frozen_native.py'
LABEL = 'P6-R12-TRANSITIVE54-OWNED-STATUS'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


assert sha(READY) == '75ee46ec683035a3243447b44f085c9493ecc6f42f2e42040d174f7dc599d24b'
ready = json.loads(READY.read_text(encoding='utf-8'))
assert ready['function_selectors'] == 16 and ready['literal_cases'] == 54
assert ready['all_original_assertions_params_waits_deadlines_held'] is True
for name, pin in ready['source_pins'].items():
    assert sha(WORK / name) == pin, name
for name, pin in ready['artifacts'].items():
    assert sha(READY.parent / name) == pin, name
actual = {line[3:] for line in subprocess.check_output(['git', 'status', '--porcelain'], cwd=WORK, encoding='utf-8').splitlines()}
assert actual == set(ready['source_pins']), actual
assert not git('diff', '--cached', '--name-only')
assert git('rev-parse', '--short=9', 'HEAD') == 'a730c0ca8'
for name, pin in {
    'src/trader/agent/brain/runtime.py': '75344d7c81b89139bc4a253191b6b912dd9355f16a508c7341e26a2b033e84da',
    'src/trader/sys/service/server.py': '52c3cce5b4c8f08d716b0ab6d414c3a6a5b87db22f727fbb4427a77562344351',
    'src/trader_domain/brain_wire.py': 'df369b2f63fe234a5b23eef2ab9d2f1dd23342adbdabf4205be3871043188600',
    'tests/unit/brain/test_runtime.py': '27a841cac2e5cd20f7300730da55e0980764e8ce8c4f71367a986ca24307db33',
    'tests/unit/service/test_brain_account_status_transport.py': '6601ca3e3a34fb06cafa9d462ff3a6d9435edda99e26aa71a2bf4233e3da0d7c'
}.items():
    assert sha(WORK / name) == pin, name
adoption = BASE / 'ROOT-source-adoption.json'
assert not adoption.exists()
adoption.write_text(json.dumps({'state': 'ROOT_ADOPTS_TRANSITIVE_INPUT_REPAIR_SOURCE_STATIC_ONLY_NATIVE54_UNRUN',
    'base': git('rev-parse', 'HEAD'), 'claim': ready['claim_sha256'], 'READY_sha256': sha(READY),
    'source_pins': ready['source_pins'], 'all_artifacts_held': True,
    'scope': 'Existing Phase6 currentSTATUS validation only onPR70, no pausedPR31/Phase9algorithm changes. ActualAdmin/currentSTATUS bootstrap +actualoldcanary whereoriginallyrequired; onepreviouscanarypass strengthened tocurrentreceipt butNOcanary. Newprovision helperadditive only, oldf658 defs/imports/defaultsheld; allasserts/params/waits/deadlinesheld.',
    'next': 'Root freeze/first16wholefunction54cases (53previousfail+1changedcanaryoverlap). Other9 retained onlywithactual inputbridge+sameintegratedreview; first63/202734 remainsRED10P53F/no fresh63 or117. No new10/old13/codec replay. FullSIZE actualsplit/manualflags/SI925/coupled/Core1001/target/P0/gates/phaseOPEN.'}, indent=2) + '\n', encoding='utf-8')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'No counter/timeout/receipt/production relaxation.'
assert lines[at[0]].count(old) == 1
lines[at[0]] = lines[at[0]].replace(old, 'No counter/timeout/receipt/production relaxation. THIScommit4source adoptedREADY75ee46ec/ROOT-source-adoption: cyclefb2ab687/repair8045646e/pool2b6858c5/helper9f083a19, allprod/oldruntime27a/newtest6601held. ScopedRuff/format/strictmypy/AST54 andalloldasserts/params/waits/default-normalization/unusedhelpersheld; f658body/importsprefix exact plusoneprovisionfunction. OriginalauthorRuffstoppreserved. NEXT firstfrozen16function54 nativeB ->fullinputbridgeother9/oldqualifiedhelperconsumers ->sameintegratedreview; no readiness untilactualresult.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'BEFOREedit/ACTIVE. Next54 (53failed+1strengthenedcanaryoverlap), other9bridge.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'BEFOREedit nowSOURCEadoptedREADY75ee/fb2a/8045/2b68/9f08/staticGREEN. NEXT first54native (53failed+1strengthenedcanaryoverlap), other9actualbridge/samepeerreview.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', *sorted(actual), 'docs/HANDOFF.md'], ['commit', '-m', 'test(p6): provide owned STATUS prerequisites to existing Core consumers'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
head = git('rev-parse', 'HEAD')
print(json.dumps({'head': head, 'adoption_sha256': sha(adoption)}), flush=True)
subprocess.run([sys.executable, '-I', '-B', str(TOOL), 'freeze', str(WORK), str(EXPORT)], cwd=ROOT, check=True)
manifest = json.loads((EXPORT / 'manifest.json').read_text(encoding='utf-8'))
assert manifest['head'] == head and manifest['file_count'] == 2029 and manifest['worktree_status_at_freeze'] == ''
spec = json.loads((READY.parent / 'selectors.json').read_text(encoding='utf-8'))
selectors = spec['whole_functions']
assert len(selectors) == len(set(selectors)) == 16
assert all(isinstance(value, str) and '::test_' in value and '[' not in value for value in selectors)
completed = subprocess.run([sys.executable, '-I', '-B', str(TOOL), 'pytest', str(EXPORT), LABEL, 'B', *selectors], cwd=ROOT)
result_path = EXPORT / (LABEL + '-result.json')
result = json.loads(result_path.read_text(encoding='utf-8'))
report = result.get('summary', {}).get('steps', {}).get('pytest-B', {}).get('report', {})
qualified = completed.returncode == 0 and result['qualified'] is True and report.get('outcomes') == {'passed': 54}
verdict = {'state': 'BOUNDED_TRANSITIVE54_NATIVE_PASS_ONLY' if qualified else 'RED_OR_UNQUALIFIED_TRANSITIVE54',
    'qualified': qualified, 'source': head, 'zip': manifest['archive_sha256'], 'files': 2029,
    'native_exit': completed.returncode, 'expected_cases': 54, 'actual_report': report,
    'result_sha256': sha(result_path), 'raw_sha256': result['log_sha256'],
    'original63_RED_retained': True, 'old_canary_overlap': 1, 'remaining9_inputreview_pending': True,
    'phase_ready': False}
target = BASE / 'ROOT-first-native54-verdict.json'
assert not target.exists()
target.write_text(json.dumps(verdict, indent=2) + '\n', encoding='utf-8')
print(json.dumps(verdict), flush=True)
raise SystemExit(0 if qualified else 1)
