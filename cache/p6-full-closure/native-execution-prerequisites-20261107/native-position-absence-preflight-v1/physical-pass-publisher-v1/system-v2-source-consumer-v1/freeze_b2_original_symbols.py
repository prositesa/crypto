from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
API = Q / 'B2_CLOSED_API_ACTUAL_CODEC.json'
api = json.loads(API.read_text(encoding='utf-8'))
path = WT / 'src/trader/store/repos/execution.py'
text = path.read_text(encoding='utf-8')
tree = ast.parse(text)
helpers = {}
for name in api['execution_eof_only']['frozen_helpers']:
    found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1, name
    node = found[0]
    helpers[name] = {'signature': ast.unparse(node.args), 'line': node.lineno,
                     'ast_sha256': hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}
assignments = {}
for node in tree.body:
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name):
                assignments[target.id] = node
    elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        assignments[node.target.id] = node
codecs = {}
for item in api['execution_eof_only']['frozen_codecs']:
    name = item.split(' ')[0]
    assert name in assignments, name
    node = assignments[name]
    codecs[name] = {'line': node.lineno, 'definition': ast.get_source_segment(text, node)}
assert len(helpers) == 11 and len(codecs) == 4
proof = {'grade': 'BEFORE_FIRST_PRODUCT_EDIT_ACTUAL_AST_SYMBOLS_ONLY',
         'api_sha256': hashlib.sha256(API.read_bytes()).hexdigest(),
         'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
         'helpers': helpers, 'codecs': codecs,
         'correction': 'ORDER nonexistent proposal symbol replaced with actual EVIDENCE before code; original df51 retained, Root ACK/no native failure.'}
target = Q / 'B2_ACTUAL_SYMBOL_FREEZE.json'
target.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print('11 original helper AST signatures and 4 actual codec definitions qualified BEFORE code.')
print('SHA256', hashlib.sha256(target.read_bytes()).hexdigest())
