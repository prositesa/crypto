import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
P = Path(__file__).parent.parent
base = 'dbd674c91'

def source(path):
    return subprocess.check_output(['git', '-C', str(WT), 'show', base + ':' + path]).decode('utf-8')

nodes = {}
for path, names in {
    'src/trader/execution/protection.py': ['_verify', '_verify_close', 'on_fills', '_join'],
    'src/trader_domain/exec_machine.py': ['_trade_fills', '_trade_flat', 'trade_step'],
    'src/trader/sys/service/recon_runtime.py': ['_query_orders', 'capture_pass'],
}.items():
    text = source(path)
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name in names:
            nodes[path + '::' + node.name] = {'line': node.lineno, 'ast_sha256': hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest(), 'calls': sorted({ast.unparse(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)})}
packet = {
    'grade': 'READONLY_ORIGINAL_SOURCE_ABI_GAP_NOT_NATIVE_CAUSE_OR_NEW_BUG_CLAIM',
    'base': base, 'scope': 'Nonzero old position with genuine fullyclosed native obligations; no invented CLOSED fixture or new Domain/OMS grant.',
    'original_nodes': nodes,
    'observed_gaps': [
        'Original _verify_close: actual own close query then actual _position. On genuine reportedzero it sets Cover.status FLAT, clearsclosing/owed, cleanup+checkpoint; there is no original trade_step call in that branch. _verify routes CLOSING/FLAT directly to _verify_close, before ordinary _join/trade_step.',
        'Original on_fills uses original TradeFillEvidence. _trade_fills adds reduced_quantity and fill_ids but does not set CLOSED. _trade_flat can set CLOSED only under actual TradeReconcileEvidence; its CLOSED policy itself does not require reduced_quantity==filled_quantity. No policy rewrite is inferred.',
        'Original Source _query_orders refuses nonPRIMARY selected records. Original _compare_order appends original selected query tuple even when same terminal state/quantity. A real SYSTEMclose native fullQuery therefore cannot be fabricated as PRIMARY.',
        'Production TradeRow/TradeLegRow references are models, ownership reader and trade_wiring consumer; search found no actual native trade/trade_leg production writer. Generic Repository.insert(CLOSED DATA) is not acceptable positive authority.',
    ],
    'required_disposition': 'Root route/qualify actual original native trade-close and SYSTEM query/financialfill lineage supplier. Keep exact original semantics and no new GET/fakeVenuePosition/clock/retry or conservativeunit release. Author original-source causal controls before any existing producer remedy; current no native cause measured for these gaps.',
    'continuation': 'Continue approved actualSource/capturedread/cut/census/typedStore/onceCoverlock/FULL/marker/receipt wiring and meaningful actual empty-obligation/trueflat-origin path, keeping nonzero closure strict/held until real supplier qualifies. Do not claim fullnonzeroabsence/default/phase closure. Root fixes runtime_inputs/UIDPAPER disjoint.',
    'source_wip': 'Only new owned Store typed pending/ref validation and Protectionabsence lock additions currently uncommitted; both Ruff/format/mypy1 GREEN, no new native. Sourcewiring continues, not stopped at DATAfoundation.'
}
path = P / 'SOURCE_ABSENCE_CLOSURE_ABI_GAP.json'
path.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
print(hashlib.sha256(path.read_bytes()).hexdigest())
