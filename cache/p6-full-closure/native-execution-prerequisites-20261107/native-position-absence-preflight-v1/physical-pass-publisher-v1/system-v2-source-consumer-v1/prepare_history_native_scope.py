from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
SELECTORS = [
    'tests/unit/service/test_native_system_query_receiver.py::test_actual_source_system_query_keeps_same_full_and_original_ownership',
    'tests/unit/service/test_native_system_query_receiver.py::test_actual_v2_system_order_is_in_the_original_owned_writer_census',
    'tests/unit/service/test_native_system_query_receiver.py::test_direct_system_data_without_original_snapshot_is_not_an_empty_census',
    'tests/unit/execution/test_ownership_supplier.py::test_original_v2_system_query_has_complete_ownership_projection',
]
FILES = sorted({selector.split('::')[0] for selector in SELECTORS})
for selector in SELECTORS:
    relative, name = selector.split('::')
    tree = ast.parse((WT / relative).read_text(encoding='utf-8'))
    assert sum(isinstance(node, ast.FunctionDef) and node.name == name for node in tree.body) == 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                assert 'request' not in {word.strip() for word in node.args[0].value.split(',')}
head = subprocess.check_output(['git', '-C', str(WT), 'rev-parse', 'HEAD']).decode().strip()
assert head == '92b09edc6c2c15617a0c8f2e8e0d396aa0bdaef5'
assert subprocess.check_output(['git', '-C', str(WT), 'status', '--porcelain=v1']).strip() == b''
report = {
    'status': 'PREPARED_ONLY_NATIVE_NOT_DISPATCHED',
    'head': head, 'production': '0ab5e0682d', 'test_source': 'c4827b62f',
    'selectors': SELECTORS, 'literal_ast_count_only': len(SELECTORS),
    'collection_count': None,
    'ordering': 'Actual Source healthy first / -x; no prior passed cohort included.',
    'resource': 'No author Docker/router release; Root coordinates actual dispatch.',
    'dependency': 'Upstream actual Engine V2 positive94 currently empty stages; cause UNKNOWN. No promotion of V1/direct DATA.',
    'setup': [
        'Synchronous native_machine_risk creates original schema/FULL baseline before entering asyncio.run.',
        'Historical directory created with parents before actual Store open; original settings_at creates its configuration parents.',
        'Original NativeMarketPlans/Engine TX1/TX2 must reach original SignedVenueClient.write; real Journal must remain SENT/UNKNOWN.',
        'Original owner and actual Writer close before opening SAME core.db with SAME Clock/current real kernel boot.',
        'Original receiver restore_durable_binance_clock_bundle remains the sole reopen restore; no second establish_restored call.',
        'Current Source RuntimeInputs/admission/intake/registry/deny-only startup behavior unchanged.',
        'Only external private peer business data changes; no Source result, typed receipt, Cover, TradeRow, plan origin, signing result or readiness is supplied.',
    ],
    'limits': 'Not default factory, external peer/signing, closedB/nonzero trade-FSM, cancellation/CAS/replay, whole Source or phase acceptance.',
    'files': {path: hashlib.sha256((WT / path).read_bytes()).hexdigest() for path in FILES},
}
target = Q / 'HISTORY_NATIVE_SCOPE_PREPARED.json'
target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report, indent=2))
print('SHA256', hashlib.sha256(target.read_bytes()).hexdigest())
