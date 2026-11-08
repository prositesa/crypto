import ast
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q = Path(__file__).parent
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
assert head == 'e1e68201b8e4f1698d43ddd84af741a862172c54'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=root)
selectors = [
    'tests/unit/service/test_native_system_query.py::test_original_native_engine_issues_system_snapshot_in_actual_tx1_and_tx2',
    'tests/architecture/test_exec_static.py::test_current_phase5_packages_use_only_allowed_controls',
    'tests/unit/execution/test_native_crash_propagation.py',
    'tests/unit/execution/test_native_trade_close.py::test_original_close_fsm_composes_model_data_without_reacquiring_cover',
    'tests/unit/execution/test_execution_tools.py::test_engine_slices_a_large_entry_and_sends_a_small_one_whole',
]
files = {}
for selector in selectors:
    path, _, name = selector.partition('::')
    tree = ast.parse((root / path).read_text(encoding='utf-8'))
    if name:
        assert any(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body)
    files[path] = hashlib.sha256((root / path).read_bytes()).hexdigest()
proof = json.loads((q / 'CURRENT_SOURCE_PROOF.json').read_text(encoding='utf-8'))
for label, data in proof['source'].items():
    assert hashlib.sha256((root / label).read_bytes()).hexdigest() == data['sha256']
log = q / 'PREGATE_CLEAN_E1E.log'
assert 'PREGATE GREEN (static)' in log.read_text(encoding='utf-8')
result = {'head': head, 'clean': True, 'source_product': proof['source'],
          'proposed_selectors': selectors, 'case_count': 45, 'new38_native': 'UNRUN',
          'current_pg': {'exit_code': 0, 'affected_paths':159, 'sha256':hashlib.sha256(log.read_bytes()).hexdigest()},
          'selector_file_sha256': files, 'native_dispatch': 'Root coordination only; not launched',
          'prior_pg63086':'INPUT_CHANGED/UNQUALIFIED despite static exit0; preserved log'}
(q / 'FROZEN_NATIVE_SCOPE_PROPOSAL.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps(result, indent=2))
