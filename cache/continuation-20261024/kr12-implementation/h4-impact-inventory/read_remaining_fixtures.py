"""Read only the remaining already-identified current primary function bodies."""
import ast
import json
from pathlib import Path
HERE = Path(__file__).parent
ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70/source')
groups = json.loads((HERE / 'integrated-a70-changed-scope-fixture-groups.json').read_text(encoding='utf-8'))
skip = {'tests/unit/risk/test_collector.py', 'tests/unit/risk/test_engine_aggregate.py', 'tests/unit/risk/test_engine_limit_properties.py'}
selected = sorted({(g['path'], g['function']) for g in groups.values() if g['path'] not in skip})
for relative, name in selected:
    text = (ROOT / relative).read_text(encoding='utf-8')
    node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
    print(f'\n--- {relative}::{name}:{node.lineno} ---\n')
    print(ast.get_source_segment(text, node))
