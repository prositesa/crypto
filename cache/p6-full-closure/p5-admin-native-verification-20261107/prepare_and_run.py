from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
WORK = ROOT / '.claude/worktrees/p5-admin-native-verification'
SOURCE_Q = ROOT / '.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/admin-native-owner-binding-v1/safety-classification-remedy'
claim = json.loads((Q / 'CLAIM_COMMIT.json').read_text(encoding='utf-8'))
HEAD = claim['head']
assert HEAD == 'e06b73f9201a78c2efa4bb1bf5bf356e2c70f40c'
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--name-only', claim['base'], HEAD], cwd=WORK, text=True).strip() == 'docs/HANDOFF.md'
ready = json.loads((SOURCE_Q / 'SOURCE_READY.json').read_text(encoding='utf-8'))
for name, row in ready['paths'].items():
    assert hashlib.sha256((WORK / name).read_bytes()).hexdigest() == row['sha256'], name
selectors = (
    'tests/unit/service/test_admin_composition.py::test_actual_native_metadata_snapshot_and_integrity_retirement',
    'tests/unit/service/test_admin_composition.py::test_native_safety_absence_is_distinct_from_existing_integrity_failure',
    'tests/unit/service/test_admin_composition.py::test_pending_native_safety_keeps_public_reads_and_retains_one_open_on_cancel',
    'tests/unit/service/test_admin_composition.py::test_post_open_held_parent_close_fault_retains_actual_safety_owner_for_retirement',
    'tests/unit/service/test_app.py::test_native_default_public_reads_survive_missing_execution_without_effect_authority',
    'tests/unit/service/test_admin_composition.py::test_native_metadata_pending_close_retains_same_job_and_store_until_reaped',
    'tests/unit/service/test_admin_composition.py::test_production_ports_bind_same_unopened_runtime_to_deferred_factory',
)
assert tuple((SOURCE_Q / 'SELECTORS.txt').read_text(encoding='utf-8').splitlines()) == selectors
total = 0
for selector in selectors:
    path, name = selector.split('::')
    tree = ast.parse((WORK / path).read_text(encoding='utf-8'))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(nodes) == 1
    count = 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
            names = ast.literal_eval(node.args[0])
            names = names.replace(' ', '').split(',') if isinstance(names, str) else names
            assert 'request' not in names
    for decorator in nodes[0].decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            count *= len(ast.literal_eval(decorator.args[1]))
    total += count
assert total == 15
caller = (ROOT / '.cache/p6-full-closure/p5-native-authority-status-20261107/run_once.py').read_text(encoding='utf-8')
for old, new in {
    "WORK=ROOT/'.claude/worktrees/p5-status-native-verification'": "WORK=ROOT/'.claude/worktrees/p5-admin-native-verification'",
    "FROZEN=Q/'frozen-d135'": "FROZEN=Q/'frozen-source'",
    "HEAD='d1358632b9283aeb5984873aaa608b0dd789bdc2'": "HEAD='" + HEAD + "'",
    "LABEL='P5-NATIVE-AUTHORITY-STATUS-D135-B'": "LABEL='P5-ADMIN-SAFETY-FIRST15-E06-B'",
    "SELECTORS=(Q/'SELECTORS.txt').read_text(encoding='utf-8').splitlines()": 'SELECTORS=' + repr(selectors),
    "report['outcomes']['passed']>=15": "report['outcomes']['passed']==15",
}.items():
    assert old in caller, old
    caller = caller.replace(old, new)
ast.parse(caller)
assert not (Q / 'run_once.py').exists()
(Q / 'run_once.py').write_text(caller, encoding='utf-8', newline='\n')
preflight = {
    'head': HEAD, 'source_fa631': ready['source_head'], 'source_base': claim['base'],
    'all_nonhandoff_inputs_exact_base': True, 'four_source_hashes': ready['paths'],
    'literal_immutable_selectors': selectors, 'literal_functions': 7, 'actual_expected_cases': 15,
    'reserved_request': 'ABSENT', 'caller_sha256': hashlib.sha256((Q / 'run_once.py').read_bytes()).hexdigest(),
    'original_runner_sha256': '367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b',
    'source_review_before_run': 'Root read actual native held-parent classifier, same original Safety barrier, physical owner capture/retirement, legacy/custom inverse, every selected new native case and default real financial-root/native public peer witness. Independent final disposition awaits actual15 result.',
    'not_accepted': 'Public transport/vault DATA and abstract native Root broker are declared; no real credentials, authorized filesystem peer custody, active slot, actual LIVE/PAPER/default-full execution, ARM or wholephase acceptance.',
    'reuse': 'No status25+1/profile16+2/history19/fullgate replay', 'phase_accepted': False,
}
(Q / 'CALLER_PREFLIGHT.json').write_text(json.dumps(preflight, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': HEAD, 'expected_cases': 15, 'selector_source': 'immutable tuple in pinned caller', 'caller_sha256': preflight['caller_sha256']}), flush=True)
subprocess.run([sys.executable, '-I', '-B', str(ROOT / '.cache/p6-full-closure/frozen_native.py'), 'freeze', str(WORK), str(Q / 'frozen-source')], cwd=ROOT, check=True)
subprocess.run([sys.executable, '-I', '-B', str(Q / 'run_once.py')], cwd=ROOT, check=True)
