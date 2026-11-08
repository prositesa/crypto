from __future__ import annotations

import ast
import copy
import hashlib
import io
import json
import tokenize
from collections import Counter
from pathlib import Path

WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
BASE = Q / 'b2-source-before-92'


def shape(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def expr(text: str) -> ast.expr:
    return ast.parse(text, mode='eval').body


def isexpr(node: ast.AST, text: str) -> bool:
    return shape(node) == shape(expr(text))


def original(path: str) -> tuple[str, ast.Module, ast.Module]:
    old = (BASE / path).read_text(encoding='utf-8')
    now = (WT / path).read_text(encoding='utf-8')
    old_noqa = Counter(token.string for token in tokenize.generate_tokens(io.StringIO(old).readline)
                       if token.type == tokenize.COMMENT and 'noqa' in token.string)
    now_noqa = Counter(token.string for token in tokenize.generate_tokens(io.StringIO(now).readline)
                       if token.type == tokenize.COMMENT and 'noqa' in token.string)
    assert not old_noqa - now_noqa, (path, old_noqa - now_noqa)
    return old, ast.parse(old), ast.parse(now)


def drop_imports(tree: ast.Module, names: set[str], modules: set[str] = frozenset()) -> None:
    kept = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            if node.module in modules:
                continue
            node.names = [item for item in node.names if item.name not in names]
            if not node.names:
                continue
        kept.append(node)
    tree.body = kept


def assignment_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return None


report = {}
execution = 'src/trader/store/repos/execution.py'
old, old_tree, now = original(execution)
assert (WT / execution).read_bytes().startswith((BASE / execution).read_bytes())
assert all(shape(a) == shape(b) for a, b in zip(old_tree.body, now.body[:len(old_tree.body)], strict=True))
report[execution] = {'entire_original_byte_prefix_and_AST_exact': True,
                     'original_functions': sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(old_tree))}

store = 'src/trader/store/repos/recon_runtime.py'
_, old_tree, now = original(store)
store_class = next(n for n in now.body if isinstance(n, ast.ClassDef) and n.name == 'NativeReconRepository')
store_class.body = [n for n in store_class.body if not (
    isinstance(n, ast.FunctionDef) and n.name in {'_trade_fill_close_references_pending', '_trade_fill_close_checkpoint_pending'}
)]
pending = next(n for n in now.body if isinstance(n, ast.ClassDef) and n.name == 'NativeTradeClosePending')
field = next(n for n in pending.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'data')
assert isexpr(field.annotation, 'NativeTradeCloseData | NativeTradeFillCloseData')
field.annotation = expr('NativeTradeCloseData')
reader = next(n for n in now.body if isinstance(n, ast.FunctionDef) and n.name == '_native_trade_close_pending_rows')
loop = next(n for n in reader.body if isinstance(n, ast.For))
branches = [n for n in loop.body if isinstance(n, ast.If) and 'trader.native-trade-close-pending.v2' in ast.unparse(n.test)]
assert len(branches) == 1
loop.body.remove(branches[0])
new_store_nodes = {'NativeTradeFillReference', 'NativeTradeFillCloseData',
    '_native_trade_fill_close_data_bytes', '_check_native_system_query_protocol',
    '_native_trade_fill_close_parent_view', '_native_trade_fill_close_reference_binding',
    '_native_trade_fill_close_rows_pending'}
new_store_assignments = {'_NATIVE_FILL_CLOSE_DATA_CODEC', '_NATIVE_TRADE_FILL_CLOSE_ORIGINAL_METHODS',
                         '_NATIVE_TRADE_FILL_CLOSE_BYTES_ORIGINAL'}
now.body = [n for n in now.body if not (
    isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in new_store_nodes
) and assignment_name(n) not in new_store_assignments]
drop_imports(now, {'ModuleType', 'outbox_pending', 'decode_order', 'Ownership', 'TradeFillEvidence',
    '_NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_CODE', '_NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_GLOBALS',
    '_NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL', '_NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE'}, {'trader.store.repos'})
assert shape(now) == shape(old_tree), 'Store whole module inverse'
report[store] = {'whole_original_module_inverse_exact': True,
                'old_B1_reader_branch_and_codec_exact': True,
                'original_functions': sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(old_tree))}

source = 'src/trader/sys/service/recon_runtime.py'
_, old_tree, now = original(source)
klass = next(n for n in now.body if isinstance(n, ast.ClassDef) and n.name == 'NativeLocalStateSource')
methods = {n.name: n for n in klass.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

# Invert only the declared literal call-site additions, guards and B2 branches.
capture = methods['capture_pass']
calls = [n for n in ast.walk(capture) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == '_capture_native_close_contexts']
assert len(calls) == 1 and {k.arg for k in calls[0].keywords} == {'system_contexts', 'receptions'}
calls[0].keywords = []
close_capture = methods['_capture_native_close_contexts']
assert [n.arg for n in close_capture.args.kwonlyargs] == ['system_contexts', 'receptions']
close_capture.args.kwonlyargs, close_capture.args.kw_defaults = [], []
inner = next(n for n in ast.walk(close_capture) if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == 'cover')
state_guard = next(n for n in inner.body if isinstance(n, ast.If) and isexpr(n.test, 'trade.state not in {TradeState.CLOSING, TradeState.UNKNOWN}'))
state_guard.test = expr('trade.state not in {TradeState.CLOSING, TradeState.UNKNOWN} or trade.open_quantity != 0')
extra = [n for n in inner.body if (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'system_fills' for t in n.targets)) or (isinstance(n, ast.If) and (isexpr(n.test, 'trade.open_quantity > 0 and not system_fills') or ('for context in system_contexts' in ast.unparse(n.test))))]
assert len(extra) == 3
inner.body = [n for n in inner.body if n not in extra]
for node in ast.walk(close_capture):
    if isinstance(node, ast.If) and isinstance(node.test, ast.BoolOp) and isexpr(node.test.values[0], 'not system_fills'):
        assert len(node.test.values) == 2
        node.test = node.test.values[1]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_NativeCloseContext':
        assert len(node.args) == 13
        node.args = node.args[:-2]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'ProtectionEvidence':
        assert isinstance(node.args[3], ast.IfExp) and isexpr(node.args[3].test, 'system_fills')
        node.args[3] = node.args[3].orelse
method = methods['_validate_native_close_captures']
for node in ast.walk(method):
    if isinstance(node, ast.For):
        node.body = [n for n in node.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
            and isinstance(n.value.func, ast.Attribute) and n.value.func.attr == '_validate_native_system_trade_fills')]
method = methods['_validate_native_close_context']
changed = [n for n in ast.walk(method) if isinstance(n, ast.Compare) and isexpr(n.left, 'fills') and len(n.comparators) == 1 and isexpr(n.comparators[0], 'context.fills')]
assert len(changed) == 1
changed[0].comparators = [ast.Constant(None)]
method = methods['_validate_native_close_commit']
added = [n for n in method.body if isinstance(n, ast.If) and isexpr(n.test, 'prepared.fills is None')]
assert len(added) == 1
method.body.remove(added[0])
method = methods['_prepare_native_close_data']
assert isexpr(method.returns, 'tuple[NativeTradeCloseData | _NativePreparedFillClose, ...]')
method.returns = expr('tuple[NativeTradeCloseData, ...]')
declaration = next(n for n in method.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'drafts')
declaration.annotation = expr('list[NativeTradeCloseData]')
for node in ast.walk(method):
    if isinstance(node, ast.For):
        node.body = [n for n in node.body if not (isinstance(n, ast.If) and isexpr(n.test, 'prepared.fills is not None'))]
method = methods['_check_native_system_query']
added = [n for n in method.body if isinstance(n, ast.For) and isexpr(n.iter, '_NATIVE_TRADE_FILL_CLOSE_ORIGINAL_METHODS')]
assert len(added) == 1
method.body.remove(added[0])
method = methods['_publish_full_owned']
for node in ast.walk(method):
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == 'close_drafts':
        node.annotation = expr('tuple[NativeTradeCloseData, ...]')
    if isinstance(node, ast.For):
        node.body = [n for n in node.body if not (isinstance(n, ast.If) and (
            isexpr(n.test, 'type(draft) is _NativePreparedFillClose') or isexpr(n.test, 'type(draft) is not NativeTradeCloseData')
        ))]
method = methods['_prepare_native_algo_batch']
calls = [n for n in ast.walk(method) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == '_prepare_native_recon_close']
assert len(calls) == 1 and isexpr(calls[0].args[2], 'context.fills')
calls[0].args[2] = ast.Constant(None)
for node in ast.walk(method):
    if isinstance(node, ast.For):
        node.body = [n for n in node.body if not (isinstance(n, ast.If) and isexpr(n.test, 'context.fills is not None'))]
klass.body = [n for n in klass.body if not (isinstance(n, ast.FunctionDef) and n.name in {
    '_capture_native_system_trade_fills', '_validate_native_system_trade_fills'})]
context = next(n for n in now.body if isinstance(n, ast.ClassDef) and n.name == '_NativeCloseContext')
context.body = [n for n in context.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id in {'fills', 'system_fills'})]
now.body = [n for n in now.body if not (isinstance(n, ast.ClassDef) and n.name in {'_NativeSystemTradeFill', '_NativePreparedFillClose'})]
operations = next(n for n in now.body if assignment_name(n) == '_SOURCE_SYSTEM_QUERY_OPERATIONS')
assert isinstance(operations.value, ast.Tuple)
operations.value.elts = operations.value.elts[:-2]
drop_imports(now, {'OrderRow', 'NativeTradeFillCloseData', '_NATIVE_TRADE_FILL_CLOSE_BYTES_ORIGINAL', '_NATIVE_TRADE_FILL_CLOSE_ORIGINAL_METHODS'})
assert shape(now) == shape(old_tree), 'Source whole module inverse'
report[source] = {'whole_original_module_inverse_exact': True,
                 'original_functions': sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(old_tree)),
                 'changed_original_methods_precisely_inverted': 9}
target = Q / 'B2_WHOLE_INVERSE.json'
report['current_inputs'] = {path: hashlib.sha256((WT / path).read_bytes()).hexdigest() for path in (execution, store, source)}
target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report, indent=2))
print('SHA256', hashlib.sha256(target.read_bytes()).hexdigest())
