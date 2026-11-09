import ast
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
old = (Q / 'historical-source-before/1.bin').read_text(encoding='utf-8')
node = next(n for n in ast.walk(ast.parse(old)) if isinstance(n, ast.FunctionDef) and n.name == '_native_trade_fill_close_rows_pending')
reader = ast.get_source_segment(old, node)
assert reader is not None
for before, after in {
    '_native_trade_fill_close_rows_pending': '_native_trade_fill_history_rows_pending',
    'trader.native-trade-close-pending.v2': 'trader.native-trade-fill-close.history.v1',
    '_NATIVE_FILL_CLOSE_DATA_CODEC': '_NATIVE_FILL_HISTORY_CLOSE_DATA_CODEC',
    '_native_trade_fill_close_data_bytes': '_native_trade_fill_history_close_data_bytes',
    '_native_trade_fill_close_reference_binding': '_native_trade_fill_history_reference_binding',
    '_native_trade_fill_close_parent_view': '_native_trade_fill_history_parent_view',
    'Actual B2 audit/cover/outbox/first-FULL causal joins.': 'Actual historical and current audit/cover/outbox/FULL causal joins.',
}.items():
    assert reader.count(before) == 1, before
    reader = reader.replace(before, after, 1)
anchor = '    if (\n'
assert anchor in reader
reader = reader.replace(anchor, '    _check_native_trade_fill_history_definitions()\n' + anchor, 1)
path = W / 'src/trader/store/repos/recon_runtime.py'
text = path.read_text(encoding='utf-8')
assert 'def _native_trade_fill_history_rows_pending(' not in text
anchor = 'def _native_trade_fill_close_rows_pending('
assert text.count(anchor) == 1
text = text.replace(anchor, reader + '\n\n\n' + anchor, 1)
anchor = '        if action == "execution.native.trade_close.pending" and (\n            payload.get("format") == "trader.native-trade-close-pending.v2"\n        ):\n'
assert text.count(anchor) == 1
branch = '''        if action == "execution.native.trade_close.pending" and (
            payload.get("format") == "trader.native-trade-fill-close.history.v1"
        ):
            pending = _native_trade_fill_history_rows_pending(writer, audit, sequence, payload)
            if pending.key in seen:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_PENDING_REPEATED")
            seen.add(pending.key)
            if pending.data.image.book is book and pending.data.image.venue_id is venue_id:
                result.append(pending)
            continue
'''
text = text.replace(anchor, branch + anchor, 1)
path.write_text(text, encoding='utf-8', newline='\n')
