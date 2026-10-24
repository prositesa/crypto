"""Targeted read of fixture domains already selected by the impact inventory."""
import ast
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70/source')
selected = {
    'tests/unit/ctl/test_risk_engine_wiring.py': ['_runtime', '_settings'],
    'tests/unit/ctl/virtual_account_support.py': ['pending_world'],
    'tests/unit/risk/test_virtual_account.py': ['_usd_row', '_coin_row'],
    'tests/unit/risk/book_support.py': ['held', 'book_inputs'],
    'tests/unit/risk/test_families.py': ['_collateral_wallets'],
}
for rel, names in selected.items():
    text = (ROOT / rel).read_text(encoding='utf-8')
    tree = ast.parse(text)
    print('\nFILE', rel)
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and any(
            isinstance(n, ast.Name) and n.id in {'SPEC', 'BTC_SPECS', 'BTC_PERP_COIN', 'BOOKS'}
            for n in ast.walk(node)
        ):
            print(ast.get_source_segment(text, node))
    for name in names:
        matches = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name]
        if not matches:
            print('IMPORTED OR ABSENT', name)
        for node in matches:
            print(f'\n{name}:{node.lineno}\n{ast.get_source_segment(text, node)}')
