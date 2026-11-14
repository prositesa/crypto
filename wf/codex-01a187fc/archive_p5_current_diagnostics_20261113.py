"""Archive a terminal original receipt and its actual pytest output; no tests."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import re
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
C = Path('\\\\?\\' + str(C.resolve()))
label = sys.argv[1]
heads = {name: '095d66566339a0744593237899a202e0490438fd' for name in ['DIAG-E2-COST-OFF-ONE-R11-A', 'DIAG-GENUINE-COST-OFF6-R8-A', 'DIAG-COLD-CURRENT-R12-A']}
heads.update({name: '395082f6dfcb29461aba670dfc39f6e05dd90776' for name in ['DIAG-E2-TIMELINE-ONE-R12-A', 'DIAG-HYG-CLOCK-DECL11-R12-A', 'DIAG-NEGATIVE-TIMELINE3-R12-A']})
heads['DIAG-E2-RETURN-ONE-R13-A'] = 'abcd9d21528cb0d9dd2a666d4c29d59a6c9f8d72'
heads['DIAG-HYG-QUERY-COLD1-R13-A'] = '117157fb2ac02ef88d999a6b20093fa15ca0dec1'
heads['DIAG-HYG-FLAT-DECL5-R15-A'] = 'bb201aedb2722921c89fa2ae0bf2198f3717fe28'
heads['DIAG-VEN-EARLY-GUARD-R14-A'] = '854012fc2269cab7b53f28026c89f1a183287d77'
heads['DIAG-VEN-FAILED-PROFILES-R14B-A'] = 'da0a4b1bb46ed6ae2e2a880580afc3fd1549b672'
heads['DIAG-VEN-EXACT21-R14C-A'] = 'b0c8c5aafe8a1e7ee3b1cdc68d3aab8ef3f91b7e'
assert label in heads
N = C / label
sha = lambda b: hashlib.sha256(b).hexdigest()
start = json.loads((N / 'START.json').read_bytes())
outer = json.loads((N / 'OUTER_RESULT.json').read_bytes())
assert outer['included_RAW_and_all_metadata_before_after_exact']
assert start['head'] == outer['head'] == heads[label]
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after and len(before['files']) == before['git_metadata_count'] == 2589
assert before['physical_included_count'] == 2588
assert sum(row['physical_status'] == 'RAW_MATCHES_GIT_BLOB' for row in before['files'].values()) == 2588
assert before['files']['deploy/router/bootstrap.toml']['physical_status'] == 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT'
F = Path(start['worktree'])
D = F / '.cache/linux-gate' / label
runs = list(D.glob('run-*/summary.json'))
assert len(runs) == 1
run = runs[0].parent
receipt_bytes = (D / 'receipt.json').read_bytes()
assert receipt_bytes == (R / '.cache/integration/receipts' / (label + '.json')).read_bytes()
receipt = json.loads(receipt_bytes)
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
for key in ['head', 'tree', 'status_porcelain', 'tracked_files', 'tracked_index_sha256']:
    assert receipt['before'][key] == receipt['after'][key]
assert receipt['before']['tracked_files'] == 2589 and receipt['before']['head'] == start['head']
assert receipt['before']['status_porcelain'] == []
raw = (run / 'pytest-A.log').read_bytes()
log = raw.decode('utf-8')
summary = json.loads(runs[0].read_bytes())
step = summary['steps']['pytest-A']
report = step['report']
assert receipt['exit'] == outer['exit'] == step['exit']
assert summary['steps']['snapshot']['files'] == 2589
assert summary['steps']['snapshot']['skipped'] == 1
# Validate producer-owned labels from this exact frozen source, then use .label.
tree = ast.parse((F / 'scripts/linux_gate.py').read_text(encoding='utf-8'))
key = next(n.value.value for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'LABEL_KEY')
assert key == 'trader.linux-gate'
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_labels')
assert ast.unparse(fn.body[-1].value) == "((LABEL_KEY, '1'), (f'{LABEL_KEY}.label', label), (f'{LABEL_KEY}.step', step))"
command = ['docker', 'ps', '-a', '--filter', 'label=' + key + '.label=' + label, '--format', '{{.ID}}']
done = subprocess.run(command, cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True, capture_output=True, text=True, encoding='utf-8')
assert not done.stdout.strip()
pins = {}
for name, data in [('receipt.json', receipt_bytes), ('summary.json', runs[0].read_bytes()), ('pytest-A.log', raw)]:
    dest = N / ('ARCHIVED_' + name)
    assert not dest.exists()
    dest.write_bytes(data)
    pins[name] = {'sha256': sha(data), 'bytes': len(data)}
markers = {}
for line in log.splitlines():
    for marker in ['ORIGINAL_EVALUATE_FAULT', 'ORIGINAL_DECISION_STEP', 'ORIGINAL_PREPARATION_TIMELINE', 'ORIGINAL_RETURN_CAUSE']:
        if line.startswith(marker + ' '):
            markers.setdefault(marker, []).append(json.loads(line[len(marker) + 1:]))
result = {
    'at': datetime.now(timezone.utc).isoformat(), 'source_head': start['head'],
    'status': 'ACTUAL_TERMINAL_PYTEST_REPORT_AND_SOURCE_IDENTITY_HELD',
    'label': label, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING',
    'outcomes': report['outcomes'], 'seconds': step['seconds'], 'pins': pins,
    'source2589meta2588RAWexact': True, 'correct_producer_label_absent': True,
    'cleanup_probe': {'command': command, 'stdout': done.stdout, 'exit': done.returncode,
        'frozen_labels_function_AST_sha256': sha(ast.dump(fn, include_attributes=False).encode('utf-8'))},
    'actual_observations': markers, 'original_failures': report['failures'],
    'cause_limit': 'Only emitted original observations establish cause at their actual reached phase. No timeout/freshness relaxation, approval default, unexecuted oracle or whole-gate credit.',
    'phase5': 'OPEN',
}
dest = N / 'ROOT_ACTUAL_RESULT.json'
assert not dest.exists()
dest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(dest), 'sha256': sha(dest.read_bytes()), 'outcomes': report['outcomes'], 'seconds': step['seconds'], 'observations': markers}, ensure_ascii=False))
