from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent


def git(*args: str) -> str:
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()


base = 'c4827b62f878f9b3152cf7ae6bcc0e3c7f6d56ea'
head = git('rev-parse', 'HEAD')
assert head.startswith('92b09edc6')
assert git('status', '--porcelain=v1') == ''
assert git('diff', '--name-only', base, head).splitlines() == ['docs/HANDOFF.md']
pg = json.loads((Q / 'history-receiver-c482/PG_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['source_command_exit'] == 0 and pg['clean_unchanged'] is True
assert pg['before']['head'] == base
for relative, expected in pg['before']['tools'].items():
    assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected
for relative, expected in pg['before']['canonical_plans'].items():
    assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected
for relative, expected in pg['before']['worktree_decisions'].items():
    assert hashlib.sha256((WT / relative).read_bytes()).hexdigest() == expected
mergebase = pg['before']['mergebase']
assert git('merge-base', head, 'origin/main') == mergebase
assert git('diff', '--name-only', mergebase, base) == git('diff', '--name-only', mergebase, head)
report = {
    'grade': 'BASELINE_DOC_ONLY_INPUT_EQUIVALENCE_NOT_NEW_DEFAULT_PREGATE',
    'original_pg_head': base, 'result_head': head,
    'only_changed_path': 'docs/HANDOFF.md',
    'all_code_tests_grants_config_tool_plan_inputs_exact': True,
    'changed_path_set_and_mergebase_unchanged': True,
    'original_default_pg_receipt_preserved': True,
    'native_all_current_controls': 'UNRUN',
    'current_origin_main': git('rev-parse', 'origin/main'),
    'pg_receipt_sha256': hashlib.sha256((Q / 'history-receiver-c482/PG_RECEIPT.json').read_bytes()).hexdigest(),
}
target = Q / 'HISTORY_PG_DOC_EQUIVALENCE.json'
target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report, indent=2))
print('SHA256', hashlib.sha256(target.read_bytes()).hexdigest())
