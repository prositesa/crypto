import ast
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
old = (Q / 'historical-source-before/1.bin').read_text(encoding='utf-8')
node = next(n for n in ast.walk(ast.parse(old)) if isinstance(n, ast.FunctionDef) and n.name == '_trade_fill_close_checkpoint_pending')
method = ast.get_source_segment(old, node)
assert method is not None
replacements = {
    '_trade_fill_close_checkpoint_pending': '_trade_fill_history_checkpoint_pending',
    'NativeTradeFillCloseData': 'NativeTradeFillHistoryCloseData',
    '_native_trade_fill_close_data_bytes': '_native_trade_fill_history_close_data_bytes',
    '_native_trade_fill_close_reference_binding': '_native_trade_fill_history_reference_binding',
    '_native_trade_fill_close_parent_view': '_native_trade_fill_history_parent_view',
    'trader.native-trade-close-pending.v2': 'trader.native-trade-fill-close.history.v1',
    'Append B2 only after actual current-FULL financial/query producers.': 'Append the separate historical reduction after actual current-FULL producers.',
}
for before, after in replacements.items():
    assert method.count(before) == 1, before
    method = method.replace(before, after, 1)
path = W / 'src/trader/store/repos/recon_runtime.py'
text = path.read_text(encoding='utf-8')
assert '_trade_fill_history_checkpoint_pending(' not in text
anchor = '    def _trade_fill_close_checkpoint_pending('
assert text.count(anchor) == 1
text = text.replace(anchor, '    ' + method + '\n\n' + anchor, 1)
path.write_text(text, encoding='utf-8', newline='\n')
