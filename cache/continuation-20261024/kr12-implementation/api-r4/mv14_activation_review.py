"""Cache-only source audit. Parses source; never imports project modules."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
HERE = CACHE / 'kr12-implementation/api-r4'
OLD = CACHE / 'linux-archives/KR12-REVIEW-68e37884d/source'

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def declarations(path: Path) -> dict[str, str]:
    tree = ast.parse(path.read_text(encoding='utf-8'))
    return {
        node.name: ast.dump(node, include_attributes=False)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }

receipt_path = HERE / 'receipt.json'
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
pin_checks = {
    name: {'expected': expected, 'actual': sha(HERE / 'source' / name)}
    for name, expected in receipt['pins'].items()
}
assert all(item['expected'] == item['actual'] for item in pin_checks.values())
relative = 'src/trader_domain/risk_aggregate.py'
before, after = declarations(OLD / relative), declarations(HERE / 'source' / relative)
unchanged = sorted(name for name in before if before[name] == after.get(name))
changed = sorted(name for name in before if before[name] != after.get(name))
added = sorted(set(after) - set(before))
assert len(before) == 41 and len(unchanged) == 41 and not changed
assert added == ['activate_settlement_venue']
result = {
    'status': 'SOURCE_ONLY_ACTIVATION_DELTA_REVIEW_CLOSED_NO_ISSUES',
    'receipt_sha256': sha(receipt_path),
    'all_13_snapshot_pins_verified': pin_checks,
    'aggregate_sha256': sha(HERE / 'source' / relative),
    'comparison_source': str(OLD),
    'existing_top_level_function_class_ASTs_unchanged': unchanged,
    'existing_declarations_changed': changed,
    'new_declarations': added,
    'old_three_helpers_exact_AST': {
        name: before[name] == after[name]
        for name in ['activate_venue', 'remove_venue', 'venue_flow']
    },
    'reviewed_semantics': [
        'The new pure helper revalidates SettlementPool, derives native USD capital from min(collateral_value, margin_equity), and starts the venue ledger at NAV1.',
        'Reference capital uses existing pool_equity_agg adverse component projection; aggregate equity/units use pool_equity_last at a fresh original quote, otherwise retained p_last/par. It never revalues pre-existing reference capital.',
        'For an existing aggregate the native dual-flow operation receives units as unit flow and reference as reference_delta. It preserves NAV/drawdown/HWM while retaining the expressly documented UNKNOWN reference-minus-unit difference.',
        'For the first aggregate its equity and units use the trip projection, its reference capital uses the adverse projection, and NAV/HWMs begin at1.',
        'Nonpositive native/reference/unit activation capital is refused. Existing conversion helpers retain their original input validation and directed rounding.',
        'No source repository, CAS, configuration admission, activation slot creation/removal, or execution authorization is added by this financial helper.',
    ],
    'authority': [
        '.cache/kr-design/PLAN.md:403-418 component equity, fixed booked reference, fresh/stale projections',
        '.cache/kr-design/PLAN.md:1553-1558 KR12 reference flow and activation',
        '.cache/kr-design/PLAN.md:1570-1580 property and activation golden',
    ],
    'oracle_read': [
        'test_activation_golden_has_distinct_usd_venue_and_aggregate_capital',
        'test_unknown_activation_preserves_the_declared_reference_and_nav_projections[False/True]',
        'test_kr12_activation_keeps_the_independent_reference_and_trip_nav_laws',
    ],
    'oracle_scope': 'Literal fresh198.72936USD/199aggregate golden plus independent Fraction reference/unit deltas, retained existing NAV/drawdown/HWM, first/existing UNKNOWN and explicit stored R-E difference. Source/oracle review only, not fresh native execution.',
    'separate_open_findings': [
        'Global USD parity helpers require actual source venue context. Root/author handling narrow book/evaluator/verifier delta; this does not invalidate the isolated activation helper review.',
        'A structurally valid empty Kraken account requires consistent actual-USD-pool branching; no nonempty Kraken USDT pool or non-Kraken USD pool is schema-valid.',
        'Native configuration/state-slot activation authority remains owned outside this pure helper; no closure claimed.',
    ],
    'execution': {'tests': 0, 'project_imports': 0, 'mutants': 0, 'docker': 0, 'source_writes': 0},
    'acceptance': 'No gate, phase, or mutation acceptance claimed. Existing saved checks were not rerun.',
}
output = HERE / 'mv14-activation-review.json'
output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(output), 'sha256': sha(output), 'existing_ASTs': len(unchanged), 'pins': len(pin_checks)}))
