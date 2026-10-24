"""Freeze the exact scoped R12 repair and its terminal static/reuse evidence."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
FILES = ('src/trader/admin/ctl/risk_wiring.py', 'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py')
final = HERE / 'final'
final.mkdir(exist_ok=False)
command = [str(ROOT / '.venv/Scripts/ruff.exe'), 'check', *FILES]
with (final / 'ruff-final3.log').open('xb') as log:
    checked = subprocess.run(command, cwd=WT, stdout=log, stderr=subprocess.STDOUT, check=False, timeout=120)
assert checked.returncode == 0
pins = {}
patch = []
for rel in FILES:
    raw = (WT / rel).read_bytes()
    copied = final / rel
    copied.parent.mkdir(parents=True, exist_ok=True)
    copied.write_bytes(raw)
    pins[rel] = hashlib.sha256(raw).hexdigest()
    before = (HERE / 'before' / rel).read_text(encoding='utf-8')
    patch.extend(difflib.unified_diff(before.splitlines(keepends=True), raw.decode('utf-8').splitlines(keepends=True), fromfile='a/' + rel, tofile='b/' + rel))
(final / 'production-and-tests.patch').write_text(''.join(patch), encoding='utf-8', newline='')
r1 = json.loads((HERE / 'static-r1/receipt.json').read_bytes())
r2 = json.loads((HERE / 'static-r2/receipt.json').read_bytes())
assert all(value['exit'] == 0 for value in r2['tools'].values())
assert r1['tools']['mypy']['exit'] == r1['tools']['format']['exit'] == 0
assert pins[FILES[0]] == r1['files'][FILES[0]] == r2['source_unchanged_from_static_r1']
assert all(pins[rel] == r2['files'][rel] for rel in FILES[1:])
nodes = [
    'tests/unit/ctl/test_risk_command.py::test_r12_optional_public_read_failure_reaches_the_native_verdict',
    'tests/unit/ctl/test_risk_command.py::test_r12_nontrading_symbol_is_refused_without_requesting_its_depth',
    'tests/unit/ctl/test_risk_command.py::test_r12_required_clock_and_unexpected_errors_remain_not_run',
]
proposed_controls = [
    'tests/unit/ctl/test_risk_command.py::test_r12_catalog_read_recovery_requires_a_fresh_native_publication',
    'tests/unit/ctl/test_risk_command.py::test_r12_check_computes_a_preview_on_one_native_public_graph[PAPER]',
]
test_source = ast.parse((WT / FILES[1]).read_bytes())
positive = next(node for node in test_source.body if isinstance(node, ast.FunctionDef) and node.name == 'test_r12_check_computes_a_preview_on_one_native_public_graph')
assert any('RiskBook.PAPER' in ast.unparse(dec) for dec in positive.decorator_list)
receipt = {
    'status': 'THREE_PATHS_FROZEN_STATIC_GREEN_NATIVE_REPAIR_VERIFICATION_PENDING',
    'worktree': str(WT), 'claim': 'PR9 2952d4fec; sync64486 EXIT0; test-only4e6a59ac6 native7causalFAIL2PASS before source repair',
    'files': pins, 'patch_sha256': hashlib.sha256((final / 'production-and-tests.patch').read_bytes()).hexdigest(),
    'scoped_static': {'final_Ruff3': {'exit': checked.returncode, 'command': command, 'log_sha256': hashlib.sha256((final / 'ruff-final3.log').read_bytes()).hexdigest()}, 'strict_mypy3_and_format3_r1': r1['tools'], 'only_changed_tests2_strict_mypy_Ruff_format_r2': r2['tools'], 'first_lint_RED_preserved_not_relabelled': True},
    'native_baseline': {'archive': str(ROOT / '.cache/continuation-20261024/linux-archives/P4-R12-PUBLIC-BOUNDARY-BASELINE'), 'source_head': '4e6a59ac6', 'raw_log_sha256': '78fc09edec93f7563a99b767d640d2b2b25af15e3cd8159ce12b0631103ae961', 'cases': 9, 'call_assertion_failures': 7, 'passes': 2, 'infra': 0, 'source_files_unchanged': 1275, 'provenance': 'Root terminal classification/pinned raw; no duplicate baseline execution by this agent.'},
    'Windows': {'status': 'COLLECTION_FCNTL_INFRA', 'actual_cases': 0, 'functional_RED_credit': 0, 'raw_original_receipt_retained': True},
    'new_native_selection': nodes, 'new_distinct_cases': 9,
    'bounded_existing_controls_recommended_due_changed_listing_helper_and_fixture_routing': proposed_controls,
    'expected_new_and_existing_focus_if_parent_selects_both': 13,
    'behavior': [
        'Only documented MarketRestError of optional reads may leave actual None and controlled operation/fault gap; no response body/URL echoed.',
        'Local REJECTED/noHTTP and all unrelated errors remain fatal; no blanket except/value/default/time fallback.',
        'Every returned CheckResult still carries the actual real engine RiskVerdict; unchanged exit mapping decides. No forced rejection for irrelevant optional facts.',
        'Depth snapshot requires the existing listed record to be TRADING; known closed status remains available to native judgment.',
        'Original sequential native fresh listing reads, deadline, shared budgets, owned projections, min-days/statistics and core fences remain.',
        'Only actual already-owned budget snapshot is printed; no weight donation or cumulative-under40 claim.',
    ],
    'reuse_proofs': {'source_listing_body_AST_identical_to_reviewed_v1_after_required_complexity_extraction': True, 'test_assertions_identical_to_native_baseline_under_one_AND_assert_split': True, 'catalog_payload_body_AST_identical_after_fixture_extraction': True, 'original_fault_response_method_AST_identical': True},
    'unchanged_required_contracts': ['CheckResult ABI', 'risk._check/run_risk', 'risk_render', 'exit_code_for_verdict', 'required corrected clock', 'virtual guard/book identity', 'core financial arithmetic', 'resource/default/limit/budget policy', 'public weight measurement'],
    'remaining': ['Root commit/archive current3 then actual native repair9 (and bounded existing controls if selected).', 'Independent peer source/raw review.', 'Only after native proof and root release may a new exact public smoke be run; original ValueError4 cause not claimed.', 'Public weight and production volume/last/funding availability remain explicit debt.'],
    'network_retries_since_failure_diagnostic': 0, 'native_repair_test_execution_by_this_agent': 0, 'phase4_complete': False,
}
(final / 'verification.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
(final / 'native-selection.json').write_text(json.dumps({'nodes': nodes, 'new_cases': 9, 'optional_existing_controls': proposed_controls, 'expected_total_if_included': 13}, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'status': receipt['status'], 'files': pins, 'verification_sha256': hashlib.sha256((final / 'verification.json').read_bytes()).hexdigest(), 'selection_sha256': hashlib.sha256((final / 'native-selection.json').read_bytes()).hexdigest(), 'patch_sha256': receipt['patch_sha256']}))
