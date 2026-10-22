"""Declared inverse AST only: do not erase arbitrary changed old code or execute candidates."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
SOURCE = HERE / sys.argv[1]
OUT = HERE / sys.argv[2]
assert not OUT.exists()
OUT.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
scope = json.loads((HERE/'root-cache-scope.json').read_bytes())
added_imports = {'COIN_M_FUNDING_HISTORY', 'START_TIME_PARAM', 'parse_coin_m_funding_history',
                 'FundingHistoryPage', 'FundingHistoryRequest', 'FundingHistoryRow', 'cast'}
records = []

class RemoveLiteral(ast.NodeTransformer):
    def __init__(self, literal):
        self.literal = literal
        self.removed = 0

    def visit_Set(self, node):
        node.elts = [element for element in node.elts if not self.drop(element)]
        return node

    def drop(self, node):
        if isinstance(node, ast.Constant) and node.value == self.literal:
            self.removed += 1
            return True
        return False

for relative, expected in scope['base_preimages'].items():
    new = (SOURCE/relative).read_bytes()
    record = {'path': relative, 'sha256': sha(new), 'preimage': expected}
    if expected is None:
        record['new_path'] = True
        records.append(record)
        continue
    old = (HERE/'preimages'/relative).read_bytes()
    assert sha(old) == expected
    before = ast.parse(old)
    after = ast.parse(new)
    inverse = copy.deepcopy(after)
    if relative.endswith('test_scope_law.py'):
        remove = RemoveLiteral('/dapi/v1/fundingRate')
        remove.visit(inverse)
        assert remove.removed == 2
    elif relative.endswith('test_market_client.py'):
        remove = RemoveLiteral('fetch_coin_m_funding_history')
        remove.visit(inverse)
        assert remove.removed == 1
    else:
        body = []
        for node in inverse.body:
            if isinstance(node, ast.ImportFrom):
                node.names = [alias for alias in node.names if alias.name not in added_imports]
                if not node.names:
                    continue
            if isinstance(node, ast.FunctionDef) and node.name in {
                '_funding_history_row', 'parse_coin_m_funding_history',
                'test_coin_m_funding_history_is_one_explicit_ordinary_weight_one_read'}:
                continue
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id in {'COIN_M_FUNDING_HISTORY', 'START_TIME_PARAM'}:
                    continue
                if node.target.id == 'MARKET_ENDPOINTS':
                    # One exact new row is removed from the existing comprehension iterable.
                    seq = node.value.args[0].generators[0].iter
                    assert sum(isinstance(n, ast.Name) and n.id == 'COIN_M_FUNDING_HISTORY' for n in seq.elts) == 1
                    seq.elts = [n for n in seq.elts if not (isinstance(n, ast.Name) and n.id == 'COIN_M_FUNDING_HISTORY')]
            if isinstance(node, ast.Assign) and any(isinstance(n, ast.Name) and n.id == '__all__' for n in node.targets):
                node.value.elts = [n for n in node.value.elts if not (isinstance(n, ast.Constant) and n.value in {'COIN_M_FUNDING_HISTORY', 'START_TIME_PARAM'})]
            if isinstance(node, ast.ClassDef) and node.name == 'BinanceMarketClient':
                assert sum(isinstance(n, ast.AsyncFunctionDef) and n.name == 'fetch_coin_m_funding_history' for n in node.body) == 1
                node.body = [n for n in node.body if not (isinstance(n, ast.AsyncFunctionDef) and n.name == 'fetch_coin_m_funding_history')]
                original_class = next(n for n in before.body if isinstance(n, ast.ClassDef) and n.name == 'BinanceMarketClient')
                assert dump(node) == dump(original_class)
                record['whole_class_inverse_exact'] = True
            body.append(node)
        inverse.body = body
    assert dump(before) == dump(inverse), relative
    old_asserts = [dump(n) for n in ast.walk(before) if isinstance(n, ast.Assert)]
    inverse_asserts = [dump(n) for n in ast.walk(inverse) if isinstance(n, ast.Assert)]
    assert old_asserts == inverse_asserts
    record.update({'whole_module_inverse_exact': True, 'old_asserts': len(old_asserts),
                   'old_ast_sha256': sha(dump(before).encode()),
                   'inverse_ast_sha256': sha(dump(inverse).encode())})
    (OUT/(Path(relative).name+'.diff')).write_bytes(''.join(difflib.unified_diff(
        old.decode('utf-8').splitlines(keepends=True), new.decode('utf-8').splitlines(keepends=True),
        fromfile='original/'+relative, tofile='candidate/'+relative)).encode())
    records.append(record)
proof = {'status': 'EXACT_DECLARED_INVERSE_AST_CACHE_ONLY', 'candidate': str(SOURCE),
         'paths': records, 'helper_sha256': sha(Path(__file__).read_bytes()),
         'functional_runtime': False}
(OUT/'proof.json').write_bytes((json.dumps(proof, indent=2)+'\n').encode())
print(json.dumps({'paths': len(records), 'all_six_inverse_exact': True, 'proof': str(OUT/'proof.json')}))
