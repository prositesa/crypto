"""Source-only domain proof. Never imports project modules or executes tests."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = ROOT / '.cache/continuation-20261024/kr12-implementation/h4-impact-inventory'
OLD = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY/source'
NEW = ROOT / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70/source'
GROUP_FILE = HERE / 'integrated-a70-changed-scope-fixture-groups.json'
PROPERTY_NAMES = {
    'test_mvp1_no_aggregate_or_venue_cap_is_ever_exceeded_by_splitting',
    'test_mvp4_an_unknown_venue_only_shrinks_an_approval',
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding='utf-8-sig'))


def ast_hash(node: ast.AST) -> str:
    return sha(ast.dump(node, include_attributes=False).encode())


def symbols(t: ast.Module) -> dict[str, ast.AST]:
    result = {}
    for node in t.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            result[node.name] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result[node.target.id] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = node
    return result


def pin(path: str, names: list[str] | None = None) -> dict:
    a, b = OLD / path, NEW / path
    sa, sb = symbols(tree(a)), symbols(tree(b))
    chosen = list(sa) if names is None else names
    nodes = []
    for name in chosen:
        x, y = sa[name], sb[name]
        assert ast_hash(x) == ast_hash(y), (path, name)
        nodes.append({'name': name, 'old_lines': [x.lineno, x.end_lineno],
                      'new_lines': [y.lineno, y.end_lineno], 'ast_sha256': ast_hash(x)})
    return {'path': path, 'old_sha256': sha(a.read_bytes()),
            'current_sha256': sha(b.read_bytes()),
            'bytes_identical': a.read_bytes() == b.read_bytes(),
            'verified_unchanged_symbols': nodes}


groups = json.loads(GROUP_FILE.read_text(encoding='utf-8-sig'))
selected = {key: row for key, row in groups.items()
            if row['path'] == 'tests/unit/risk/test_engine_aggregate.py'
            or row['function'] in PROPERTY_NAMES}
assert selected
source_pins = [
    pin('tests/unit/risk/test_engine_aggregate.py'),
    pin('tests/unit/risk/test_engine_limit_properties.py', sorted(PROPERTY_NAMES)),
    pin('tests/unit/risk/strategies.py'),
    pin('tests/unit/risk/family_support.py'),
    pin('tests/unit/risk/input_support.py'),
]
for row in selected.values():
    old_nodes = symbols(tree(OLD / row['path']))
    new_nodes = symbols(tree(NEW / row['path']))
    row['named_function_ast_sha256'] = ast_hash(old_nodes[row['function']])
    assert row['named_function_ast_sha256'] == ast_hash(new_nodes[row['function']])

result = {
    'schema': 'kr12-aggregate-fixture-domain-review-v1',
    'status': 'CLOSED_SOURCE_DOMAIN_PROOF',
    'scope': 'Only original aggregate world/callers and two named original limit properties; no runtime or oracle-strength review.',
    'old_source': str(OLD), 'current_source': str(NEW),
    'current_head': json.loads((NEW.parent / 'manifest.json').read_text())['head'],
    'source_pins': source_pins,
    'group_inventory_sha256': sha(GROUP_FILE.read_bytes()),
    'selected_groups': selected,
    'group_count': len(selected),
    'unique_payload_ids': sorted({p for r in selected.values() for p in r['affected_payload_ids']}),
    'manual_source_findings': [
        {
            'topic': 'Original aggregate world',
            'evidence': ['test_engine_aggregate.py:216-289', 'family_support.py:80-99,117-158,224-227,344-370', 'input_support.py:232-301'],
            'finding': 'world fixes the candidate to Binance USD_M CRYPTO_PERPETUAL family_spec. family_case defaults its account pool to make_pool USDT. world adds only BYBIT_LINEAR USDT and optional OKX_SWAP USDT. own/held/working/reservation rows in the selected callers are made with USD_M or BYBIT_LINEAR helpers; all explicit isolated/reservation margins inherit USDT. No selected caller supplies a Kraken venue, USD margin asset, settlement quote/history/basis, or settlement policy.',
        },
        {
            'topic': 'Actual aggregate exceptions/caller modifications',
            'evidence': ['test_engine_aggregate.py:517-586,718-741,1157-1216,1253-1277,1562-1595,1691-1722'],
            'finding': 'Freshness flaws alter Binance/Bybit/OKX stamps, reconciliation or operating state; _flaws adds Bybit BTC positions/entries/reservations; _volatile alters statistics; _widening changes a Binance USD_M held position/protection. Those operations do not replace pools or assets with Kraken USD components. Equity values described as USD are valuation units, not a PoolBalance.asset USD token.',
        },
        {
            'topic': 'Two original property domains',
            'evidence': ['strategies.py:711-723,749-787,802-868,975-1030,1039-1130,1141-1193,1217-1280,1322-1485', 'test_engine_limit_properties.py:1831-1908,2019-2049'],
            'finding': 'MV_VENUES and MV_SEGMENTS explicitly enumerate Binance USD_M, Bybit linear, OKX swap only. mv_draws chooses subsets of those constants; MvDraw.all_fresh changes only freshness. _mv_account calls make_pool with the default USDT asset. _mv_position and _mv_reservation inherit margin_asset USDT. mv_world_of composes those accounts/rows and the candidate entry is Binance; all @example values stay in that same finite venue domain. No Kraken/USD pool or configured SettlementTerms can be produced by these strategies.',
        },
        {
            'topic': 'KR12 branch applicability',
            'evidence': ['risk_book._asset_usd', 'risk_evaluate._usd/_usd_fraction and _RawGates settlement predicates', 'risk_verify._Check._usd and _RawGates._settlement'],
            'finding': 'These fixture inputs take the legacy no-actual-Kraken-USD-pool branch; new optional settlement data/policy default to None. Every required owning-venue conversion keyword is passed for an existing USDT row, so the new venue-specific USD parity branch is not entered. This establishes source-domain applicability of unchanged original named witnesses; it does not create fresh kill credit or prove all Phase4 acceptance.',
        },
    ],
    'limitations': [
        'No project module imported, no tests, network, mutation, gate or Git operation performed.',
        'Only selected inventory groups and direct fixture construction were inspected; collector and INDEP groups remain peer-owned.',
        'Original accepted results retain original snapshot provenance. This receipt supplies current-source fixture-domain reasoning, not a new native execution.',
    ],
    'helper_sha256': sha(Path(__file__).read_bytes()),
}
out = HERE / 'aggregate-fixture-review.json'
out.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'groups': len(selected),
                  'payloads': len(result['unique_payload_ids']),
                  'path': str(out), 'sha256': sha(out.read_bytes())}))
