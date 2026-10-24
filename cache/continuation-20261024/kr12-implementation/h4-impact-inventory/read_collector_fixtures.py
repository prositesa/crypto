"""Extract only already identified current named fixtures for human source reading."""
import ast
import json
from pathlib import Path

HERE = Path(__file__).parent
ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70/source')
groups = json.loads((HERE / 'integrated-a70-changed-scope-fixture-groups.json').read_text(encoding='utf-8'))
relative = 'tests/unit/risk/test_collector.py'
names = sorted({g['function'] for g in groups.values() if g['path'] == relative})
text = (ROOT / relative).read_text(encoding='utf-8')
tree = ast.parse(text)
for name in names:
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    print(f'\n--- {name}:{node.lineno} ---\n')
    print(ast.get_source_segment(text, node))
