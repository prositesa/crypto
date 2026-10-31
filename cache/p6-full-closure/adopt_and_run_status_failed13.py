from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/affected-old-inputs-v1/failed13-journal-directory-v1'
READY = BASE / 'author-ready-v1/READY.json'
NAME = 'tests/unit/brain/test_runtime.py'
EXPORT = ROOT / '.cache/p6-coreold2'
TOOL = ROOT / '.cache/p6-full-closure/frozen_native.py'
LABEL = 'P6-R12-FAILED13-JOURNAL-PATH'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


assert sha(READY) == 'fd3928ee6200425502e8f93ff760da075b9ee62334823ada9863a407931ac71a'
ready = json.loads(READY.read_text(encoding='utf-8'))
assert ready['failed_literal_cases'] == 13 and ready['changed_functions'] == 6
assert sha(WORK / NAME) == ready['source_after_sha256'] == '27a841cac2e5cd20f7300730da55e0980764e8ce8c4f71367a986ca24307db33'
for name, pin in ready['artifacts'].items():
    assert sha(READY.parent / name) == pin, name
assert git('rev-parse', 'HEAD') == '9d1e269dee69fa54762b1ee3dadb70762ff33313'
assert not git('diff', '--cached', '--name-only')
status = subprocess.check_output(['git', 'status', '--porcelain'], cwd=WORK, encoding='utf-8').splitlines()
assert status == [' M ' + NAME], status
adoption = BASE / 'ROOT-source-adoption.json'
assert not adoption.exists()
adoption.write_text(json.dumps({'state': 'ROOT_PATH_ONLY_SOURCE_ADOPTION_NATIVE_FAILED13_UNRUN',
    'source_sha256': sha(WORK / NAME), 'READY_sha256': sha(READY), 'claim': ready['claim_sha256'],
    'all_artifact_hashes_held': True, 'functions': 6, 'literal_cases': 13,
    'source': 'Only six actual0700 journal child creations plus Journal.open first arg, complete prior AST normalized exact; alloldasserts/defaults/params/imports/helper/prod held.',
    'review': 'Original bounded source48366fa3 and actualnative-layout finding16b76ccd retained. Pathrepair/passing13 inputbridge needs sameintegratedreview after actualfailed13 result. First26 result91fb remains RED13P13F; no activation/Journalproduction defect inferred.',
    'open': 'SIZE actualsplit/manualflags/SI925/coupledproducer/Core1001/target/P0/gates/phase/merge/release/deploy.'}, indent=2) + '\n', encoding='utf-8')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT immutable repairREADY -> Root frozenfailed13 ONLY -> exact prior13 input bridge + same integrated review. First26 remainsRED/notfresh26 or39.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'THIScommit path-only repairsource27a841ca/READYfd3928ee/ROOT-source-adoption adopted: exactsix0700 journalchildren+openarg only, normalization restoresentireoldmoduleAST/oldasserts/defaults/params/imports/prodheld, scopedstaticsGREEN. SourceAST review48366fa3 bounded/actuallayout finding16b76ccd OPEN pendingqualification; no productionIR. NEXT first frozenfailed13 ONLY -> fullmanifest/prior13 bridge -> sameintegratedreview. First26 remainsRED/notfresh26 or39.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'authorACTIVE/sixfunctions/new0700journalchildonly; NEXT failed13 native + prior13 actualbridge/integratedreview.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'SOURCE27a841/READYfd3928 adopted/oldasserts+entireASTnormalizedheld; NEXT frozen failed13 ONLY + prior13 actualbridge/integratedreview. SourceAST48366 bounded, actuallayout16b76 OPEN untilnativeproof.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', NAME, 'docs/HANDOFF.md'], ['commit', '-m', 'test(p6): isolate STATUS regression journals from fixture data'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
head = git('rev-parse', 'HEAD')
print(json.dumps({'source_head': head, 'ROOT_adoption_sha256': sha(adoption)}), flush=True)
subprocess.run([sys.executable, '-I', '-B', str(TOOL), 'freeze', str(WORK), str(EXPORT)], cwd=ROOT, check=True)
manifest = json.loads((EXPORT / 'manifest.json').read_text(encoding='utf-8'))
assert manifest['head'] == head and manifest['file_count'] == 2029 and manifest['worktree_status_at_freeze'] == ''
claim = json.loads((BASE / 'CLAIM.json').read_text(encoding='utf-8'))
selectors = [row['selector'] for row in claim['write_scope'][NAME]]
assert len(selectors) == len(set(selectors)) == 6
completed = subprocess.run([sys.executable, '-I', '-B', str(TOOL), 'pytest', str(EXPORT), LABEL, 'B', *selectors], cwd=ROOT)
result_path = EXPORT / (LABEL + '-result.json')
result = json.loads(result_path.read_text(encoding='utf-8'))
report = result.get('summary', {}).get('steps', {}).get('pytest-B', {}).get('report', {})
qualified = completed.returncode == 0 and result['qualified'] is True and report.get('outcomes') == {'passed': 13}
verdict = {'state': 'BOUNDED_FAILED13_PATH_REPAIR_NATIVE_PASS_ONLY' if qualified else 'RED_OR_UNQUALIFIED_FAILED13_PATH_REPAIR',
    'qualified': qualified, 'expected_cases': 13, 'actual_outcomes': report.get('outcomes'), 'native_exit': completed.returncode,
    'source': head, 'zip': manifest['archive_sha256'], 'files': manifest['file_count'],
    'result_sha256': sha(result_path), 'raw_sha256': result['log_sha256'],
    'remaining': 'Root exact prior13 manifest/AST/inputbridge and sameintegratedreview; neverfresh26/39 orphase/merge/deploy.'}
verdict_path = BASE / 'ROOT-first-failed13-verdict.json'
assert not verdict_path.exists()
verdict_path.write_text(json.dumps(verdict, indent=2) + '\n', encoding='utf-8')
print(json.dumps(verdict), flush=True)
raise SystemExit(0 if qualified else 1)
