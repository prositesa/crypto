"""Correct collection-only count with original receipt preserved; seal source/test baseline pins."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'


def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


receipt_path = HERE / 'baseline-windows/receipt.json'
original = receipt_path.read_bytes()
(receipt_path.parent / 'receipt.original.json').write_bytes(original)
receipt = json.loads(original)
receipt.update({'status': 'WINDOWS_COLLECTION_INFRA_NO_NATIVE_CASES', 'executed_case_count': 0, 'collection_pseudo_cases': receipt['cases'], 'cases': [], 'functional_assertion_failures': 0, 'reason': 'ModuleNotFoundError fcntl through app/exchange/real_wiring/store.writer_lock', 'original_receipt': pin(receipt_path.parent / 'receipt.original.json')})
receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
rels = ('src/trader/admin/ctl/risk_wiring.py', 'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py')
pins = {rel: pin(WT / rel) for rel in rels}
assert pins[rels[0]]['sha256'] == json.loads((HERE / 'before.json').read_bytes())['files'][rels[0]]
for rel in rels:
    compile((WT / rel).read_bytes(), str(WT / rel), 'exec')
selected = {
    'test_r12_optional_public_read_failure_reaches_the_native_verdict': 6,
    'test_r12_nontrading_symbol_is_refused_without_requesting_its_depth': 1,
    'test_r12_required_clock_and_unexpected_errors_remain_not_run': 2,
}
module = ast.parse((WT / rels[1]).read_bytes())
assert all(sum(isinstance(node, ast.FunctionDef) and node.name == name for node in module.body) == 1 for name in selected)
seal = {'status': 'PRODUCTION_FROZEN_NATIVE9_BASELINE_REQUIRED', 'files': pins, 'new_node_parameters': selected, 'expected_native_cases': sum(selected.values()), 'windows_collection_infra': pin(receipt_path), 'windows_actual_executed': 0, 'source_repair_started': False, 'no_fcntl_stubs_or_shadow_tests': True}
target = HERE / 'baseline-ready.json'
target.write_text(json.dumps(seal, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'seal': pin(target), 'files': pins}))
