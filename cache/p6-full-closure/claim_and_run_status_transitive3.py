from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1'
OUT = BASE / 'transitive-existing-inputs-v1'
FILES = ['tests/unit/brain/test_cycle.py', 'tests/unit/brain/test_cycle_repair.py', 'tests/unit/brain/test_pool_runtime.py']
TOOL = ROOT / '.cache/p6-full-closure/frozen_native.py'
EXPORT = ROOT / '.cache/p6-coretrans1'
LABEL = 'P6-R12-TRANSITIVE3-FIRST'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=WORK, encoding='utf-8').strip()
review = BASE / 'affected-old-inputs-v1/failed13-journal-directory-v1/independent-native13-prior13-review.json'
assert sha(review) == '0abb5b2ba0a51063f20aa42e0fc8a304306954ce7df750df5fc762871df948a1'
OUT.mkdir()
inventory = {}
for name in FILES:
    tree = ast.parse((WORK / name).read_text(encoding='utf-8'))
    tests = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_')]
    inventory[name] = {'source_sha256': sha(WORK / name), 'functions': tests}
assert sum(len(row['functions']) for row in inventory.values()) == 19
claim = {
    'state': 'ROOT_FIRST_NATIVE_EXISTING_TRANSITIVE_CORE_INPUTS_BEFORE_DISPATCH_NO_SOURCE_EDIT',
    'owner': 'ROOT01a187fc / win-naji', 'PR': 70, 'files': inventory,
    'reason': 'These exact three transitive input modules were explicitly left unqualified in author e39b/4ae and current HANDOFF. Runtime._prepare/forecast_routes changed to require current completed STATUS; unchanged AST is not unchanged input behavior. First current-source qualification, not a replay of completed GREEN.',
    'scope': 'Existing Core dispatch/cycle/pool consumers of actual Phase6 runtime inputs; no new Phase9 functionality, decisions or source production expansion. Existing algorithms/thresholds/asserts remain readonly. Native failures must be causally diagnosed and separately claimed before any source change.',
    'preflight': 'Literal three file selectors/19 testdefinitions AST verified, frozen_native preflight checks all literal parametrize names including reserved request. No test imports for discovery. Parameter count left to actual collection; zero deselection/skip/error required for any qualification.',
    'execution': 'Root existing native x86 legB only, immutable committed Git export/allsource+ZIP+imagebeforeafter. Network-none gate/fake channels DATA, no paid/model/network/LIVE/router tests. Reuse all prior new10+retained26 and repaired13+prior13; do not repeat them.',
    'remaining': 'Same integrated source/input/result review, actual transitive current inputs, SIZE actualsplit/manualclassifier/SI925/coupledfactory/Runner/SBox/Root/Core1001/ARM/target/P0/fullgates/phase/merge/release/deployOPEN.'
}
(OUT / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
pin = sha(OUT / 'CLAIM.json')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT sameintegrated exactpath/input/native13+prior13 review p7ACTIVE; first26 remainsRED/notfresh26 or39. Nonselected cycle/pool transitive scope stillunqualified.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Sameintegrated exactpath/native13+prior13 review0abb5b2b/reportc27ad CLOSED bounded fixture/input finding; originalfirst26 remainsRED/notfresh26 or39. NEXT ROOTfirstqualification of three previously explicit unqualified transitive cycle/cycle_repair/pool_runtime modules, claim' + pin[:12] + ' BEFOREdispatch/19defs readonly; actualcollectioncount/strictnative result required. This is existingPhase6Core changed-input regression scope, no Phase9 feature expansion or test/prod edits before actualcausalRED.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'SourceAST48366 bounded, actuallayout16b76 awaiting sameintegrated closure afterthisnativeproof; transitiveotherchecks/phaseOPEN.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Actuallayout/inputfinding reviewed0abb CLOSED bounded; transitive3 current-input FIRSTnative claimed' + pin[:12] + '/19defs readonly pending actualresult, fullphaseOPEN.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): close bounded fixture review and claim transitive inputs'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=WORK, encoding='utf-8').strip()
print(json.dumps({'claim_sha256': pin, 'source_head': head, 'files': FILES}), flush=True)
subprocess.run([sys.executable, '-I', '-B', str(TOOL), 'freeze', str(WORK), str(EXPORT)], cwd=ROOT, check=True)
manifest = json.loads((EXPORT / 'manifest.json').read_text(encoding='utf-8'))
assert manifest['head'] == head and manifest['file_count'] == 2029 and manifest['worktree_status_at_freeze'] == ''
completed = subprocess.run([sys.executable, '-I', '-B', str(TOOL), 'pytest', str(EXPORT), LABEL, 'B', *FILES], cwd=ROOT)
result_path = EXPORT / (LABEL + '-result.json')
result = json.loads(result_path.read_text(encoding='utf-8'))
verdict = {'state': result['state'], 'qualified': result['qualified'], 'source': head, 'zip': manifest['archive_sha256'],
    'files': 2029, 'native_exit': completed.returncode, 'result_sha256': sha(result_path), 'raw_sha256': result['log_sha256'],
    'actual_report': result.get('summary', {}).get('steps', {}).get('pytest-B', {}).get('report', {}),
    'phase_ready': False}
(OUT / 'ROOT-first-native-verdict.json').write_text(json.dumps(verdict, indent=2) + '\n', encoding='utf-8')
print(json.dumps(verdict), flush=True)
raise SystemExit(0 if completed.returncode == 0 and result['qualified'] else 1)
