from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/cap1-actual-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
joined = json.loads((B / 'portal-runtime-next-v1/dependency-current193-failed3-v1/RESULT.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == joined['head']
assert subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip() == joined['tree']
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
assert len(joined['source9']) == 9 and all(sha((W / n).read_bytes()) == pin for n, pin in joined['source9'].items())
for name in joined['dependency3_exact']:
    assert (W / name).read_bytes() == subprocess.check_output(['git', 'show', joined['parents'][1] + ':' + name], cwd=W)
cp = B / 'portal-runtime-next-v1/remaining74-v1/failed-cap1-repair-v1/CHECKPOINT.json'
assert sha(cp.read_bytes()) == '857fe36a27b93ab757b162d30e03b415b70002168186e2f68963263c15ab12ec'
q = json.loads(cp.read_text(encoding='utf-8'))
name, fn = q['selector'].split('::')
t = ast.parse((W / name).read_text(encoding='utf-8'))
ns = [n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == fn]
assert len(ns) == 1 and not ns[0].decorator_list and q['selected_literal_cases'] == 1
original = B / 'portal-runtime-next-v1/integrated-review-v1/FINAL_SOURCE_REVIEW.json'
delta = B / 'portal-runtime-next-v1/integrated-review-v1/DELTA_CAP_SUBJECT_REVIEW.json'
assert sha(original.read_bytes()) == '634590cd8ee821ccdeef0a650200624d1f8ffc925ae0c98e063ee70b8b8e62e6'
assert sha(delta.read_bytes()) == '08c1574e5672ad8dfaddaf11cfbb07ee32ef64320a0f83d4ed10aed94d3363b8'
prior = json.loads((B / 'portal-runtime-next-v1/dependency-current193-subject-v1/RESULT.json').read_text(encoding='utf-8'))['source9']
assert all(prior[n] == pin for n, pin in joined['source9'].items() if n != name)
upstream = B / 'root-remaining235-v1/failed3-mapping-actual-v1/DIAG-P6-STARTUP-FAILED3-MAPPING-A/ROOT_ACTUAL_RESULT.json'
assert sha(upstream.read_bytes()) == '289e2e9ae1168baeb7613994cbb561197ebf9759cda52a45cd197558bb15092f'
assert json.loads(upstream.read_bytes())['outcomes'] == {'passed': 3}
E.mkdir()
(E / 'SELECTORS.json').write_text(json.dumps([q['selector']], indent=2) + '\n', encoding='utf-8', newline='\n')
qualification = {'head': joined['head'], 'tree': joined['tree'], 'count': joined['count'], 'source9': joined['source9'], 'unchanged8_vs_original_batch': True, 'original_batch_C0': sha(original.read_bytes()), 'delta1_C0': sha(delta.read_bytes()), 'upstream3_fixture_and_MF_exact': joined['dependency3_exact'], 'upstream_failed3_actual': sha(upstream.read_bytes()), 'selected': [q['selector']], 'cases': 1, 'scope': 'SOURCE_QUALIFICATION_ONLY_CAP1_RUNTIME_REQUIRED_NORMAL_AND_PHASE_STILL_OPEN', 'prior73_and_healthy1_preserved_no_replay': True}
(E / 'PREFLIGHT.json').write_text(json.dumps(qualification, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_CAP1_PREFLIGHT', sha((E / 'PREFLIGHT.json').read_bytes()), sha((E / 'SELECTORS.json').read_bytes()))
