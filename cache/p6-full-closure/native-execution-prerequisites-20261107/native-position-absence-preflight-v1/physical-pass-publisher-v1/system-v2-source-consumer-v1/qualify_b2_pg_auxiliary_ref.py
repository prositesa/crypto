from __future__ import annotations

import copy
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
receipt_path = Q / 'b2-receiver-a17/PG_RECEIPT.json'
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['source_command_exit'] == 0 and receipt['clean_unchanged'] is False
before, after = copy.deepcopy(receipt['before']), copy.deepcopy(receipt['after'])
old_ref, new_ref = before.pop('origin_main'), after.pop('origin_main')
assert before == after, 'Only the auxiliary origin ref may differ'


def git(*args: str) -> str:
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()


assert git('diff', '--name-only', old_ref, new_ref).splitlines() == ['docs/HANDOFF.md']
assert git('diff', '--numstat', old_ref, new_ref) == '2\t0\tdocs/HANDOFF.md'
assert git('rev-parse', 'HEAD') == before['head']
assert git('status', '--porcelain=v1') == ''
assert git('merge-base', 'HEAD', old_ref) == git('merge-base', 'HEAD', new_ref) == before['mergebase']
for relative, expected in before['tools'].items():
    assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected
for relative, expected in before['canonical_plans'].items():
    assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected
log = (Q / 'b2-receiver-a17/PREGATE.log').read_text(encoding='utf-8')
assert 'PREGATE GREEN (static)' in log and '159 affected paths' in log
report = {
    'grade': 'AUXILIARY_ORIGIN_REF_DOC_ONLY_INPUT_EQUIVALENCE_FOR_ROOT_DISPOSITION',
    'original_wrapper_exit': 1, 'original_receipt_clean_flag': False,
    'original_receipt_unchanged': True,
    'source_command': 'GREEN_STATIC159_NOT_NATIVE',
    'head': before['head'], 'old_origin_ref': old_ref, 'after_origin_ref': new_ref,
    'exact_origin_ref_delta': {'docs/HANDOFF.md': {'additions': 2, 'deletions': 0}},
    'all_code_tests_grants_config_tools_plans_source_mergebase_held': True,
    'current_origin_ref': git('rev-parse', 'origin/main'),
    'original_receipt_sha256': hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
    'native': 'UNRUN_NO_RESOURCE_RELEASE_NO_OVERRIDE',
}
target = Q / 'B2_PG_AUXILIARY_REF_DOC_EQUIVALENCE.json'
target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report, indent=2))
print('SHA256', hashlib.sha256(target.read_bytes()).hexdigest())
