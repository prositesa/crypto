"""Seal released two-testpath observations and unchanged assertion/native boundaries."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
BASE = ROOT / '.cache/continuation-20261024/linux-archives/P4-R12-FINAL/source'
HERE = Path(__file__).resolve().parent
OUT = HERE / 'instrumentation-v1'
OUT.mkdir(exist_ok=False)
paths = ['tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py']
pins, patches = {}, []
for path in paths:
    old, new = (BASE / path).read_bytes(), (WT / path).read_bytes()
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(new)
    pins[path] = {'before_sha256': hashlib.sha256(old).hexdigest(), 'after_sha256': hashlib.sha256(new).hexdigest()}
    patches.extend(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile='a/' + path, tofile='b/' + path))
(OUT / 'observation-only.patch').write_text(''.join(patches), encoding='utf-8', newline='')
def selected(file):
    module = ast.parse(file.read_bytes())
    return next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == 'test_r12_catalog_read_recovery_requires_a_fresh_native_publication')
old_test, new_test = selected(BASE / paths[0]), selected(WT / paths[0])
old_asserts = [ast.dump(node.test, include_attributes=False) for node in ast.walk(old_test) if isinstance(node, ast.Assert)]
new_asserts = [ast.dump(node.test, include_attributes=False) for node in ast.walk(new_test) if isinstance(node, ast.Assert)]
assert old_asserts == new_asserts
wire_path = 'src/trader/admin/ctl/risk_wiring.py'
assert (BASE / wire_path).read_bytes() == (WT / wire_path).read_bytes()
static = ROOT / '.cache/continuation-20261024/r12-clock-repair/catalog-observation-static/receipt.json'
tools = json.loads(static.read_bytes())
assert all(row['exit'] == 0 for row in tools['tools'].values())
assert tools['files'] == {path: pins[path]['after_sha256'] for path in paths}
document = {
    'status': 'TWO_TESTPATH_OBSERVATION_FROZEN_NATIVE_PENDING_ROOT_CHECKPOINT',
    'scope': paths, 'pins': pins,
    'baseline_source_head': 'dddaf3b50576d68acd9c160b73c90c92e42835b2',
    'unchanged_assertion_predicates': len(old_asserts),
    'all_numeric_verdict_and_effect_predicates_preserved': True,
    'unchanged_native_risk_wiring_sha256': hashlib.sha256((WT / wire_path).read_bytes()).hexdigest(),
    'observation': ['exact unchanged helper deadline argument and monotonic entry/exit', 'real HTTP catalog ordinal/host/start/return timestamps', 'genuine clock publication root_before/root_after and timestamps', 'actual OwnedInstruments row availability after original native helper returns'],
    'wrapper_calls_original_once_with_all_five_arguments_unchanged': True,
    'no_new_awaited_work_or_sleep_besides_original_native_calls': True,
    'clock_deadline_gate_or_numeric_limits_changed': False,
    'static_receipt': str(static),
    'native_required_selector': 'tests/unit/ctl/test_risk_command.py::test_r12_catalog_read_recovery_requires_a_fresh_native_publication[1-False-True]',
    'native_or_network_execution': 0,
    'fullgate_old_cause_not_claimed_proven_or_fixed': True,
    'future_fix_conditional': 'Only implement a deterministic fixture after actual evidence identifies deadline/race; never enlarge product deadline or accept refusal as the positive oracle.',
}
out = OUT / 'receipt.json'
out.write_text(json.dumps(document, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'receipt': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'assertions_preserved': len(old_asserts), 'pins': pins}))
