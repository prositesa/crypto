from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
SOURCE = 'src/trader/sys/service/recon_runtime.py'
STORE = 'src/trader/store/repos/recon_runtime.py'
SUPPLIER = 'src/trader/execution/protection.py'
DOMAIN = 'src/trader_domain/exec_machine.py'
OMS = 'src/trader/execution/oms.py'
NAMES = {
    SOURCE: ['capture_pass', '_capture_native_close_contexts', '_validate_native_close_context',
             '_prepare_native_close_data', '_validate_native_close_commit', '_publish_full_owned'],
    STORE: ['NativeTradeCloseData', '_native_trade_close_data_bytes', '_native_trade_close_pending_rows'],
    SUPPLIER: ['_prepare_native_recon_close', '_send_close', '_record_close'],
    DOMAIN: ['_trade_fills', '_trade_flat', '_trade_reconcile'],
    OMS: ['_query_captured_fills', '_system_query_data_pending', '_system_query_order_pending'],
}
pins = {}
for path, names in NAMES.items():
    raw = (ROOT / path).read_bytes()
    tree = ast.parse(raw.decode('utf-8'))
    items = {}
    for name in names:
        found = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name]
        assert len(found) == 1, (path, name)
        node = found[0]
        items[name] = {'line': node.lineno, 'end': node.end_lineno,
                       'ast_sha256': hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}
    pins[path] = {'sha256': hashlib.sha256(raw).hexdigest(), 'nodes': items}
proposal = {
    'grade': 'SOURCE_FEATURE_GAP_PREFLIGHT_ONLY_NO_PRODUCT_EDIT_NO_NATIVE_CAUSE',
    'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
    'same_task': 'PR156 actual Source/financial SAMEFULL and Cover custody; no new lane or schema.',
    'facts': [
        'Existing Source close capture requires CLOSING/UNKNOWN and open_quantity==0; any current-pass trade fill is refused.',
        'Existing Source close context requires fills is None; existing NativeTradeCloseData/v1 carries no fill evidence or physical fill references.',
        'Original Protection supplier already accepts optional TradeFillEvidence, applies original trade_step ONCE for fills then ONCE for original reconcile, validates actual moved ledger quantity, and installs one final composed B.',
        'Original reducing fill reducer preserves filled_quantity and first-fill/deadline fields, deduplicates original (order_id,trade_id), and rejects reductions beyond filled quantity.',
        'Original Binance read parser joins actual orderId to clientID before emitting VenueFill. No Source CID or opaque orderID invention is needed.',
        'Original Desk._send_close records the actual CLOSING transition through _record_close only after original ACCEPTED/IN_FLIGHT report; a direct Engine syscall alone is not that trade-state producer.',
    ],
    'proposed_scope': {
        'source_existing_nodes': ['_NativeCloseContext', 'capture_pass', '_capture_native_close_contexts',
            '_validate_native_close_captures', '_validate_native_close_context', '_prepare_native_close_data',
            '_validate_native_close_commit', '_publish_full_owned', '_require_native_closed_cover_proof'],
        'source_new_private_nodes': ['_NativeSystemTradeFill', '_capture_native_system_trade_fills',
            '_validate_native_system_trade_fills'],
        'store_additive_nodes': ['NativeTradeFillCloseData', 'NativeTradeFillReference',
            '_native_trade_fill_close_data_bytes', '_native_trade_fill_close_rows_pending',
            '_trade_fill_close_checkpoint_pending'],
        'store_existing_branches_only': ['_native_trade_close_pending_rows and owned close/census return union'],
        'tests': ['tests/unit/service/test_native_system_query_receiver.py: actual close-B physical controls',
                  'tests/unit/store/new whole typed-codec/physical-reference test module (name before claim)'],
        'untouched': ['Protection/Domain/OMS algorithms', 'schema', 'FULL5',
            'single/group/chain ALGO records', 'legacy nil-fill close-v1 record/codec/reader branch',
            'STREAM first reception/unknown boot', 'RuntimeInputs/admission/intake/SafeBox'],
    },
    'capture': [
        'Pass actual orders/system contexts/receptions already captured BEFORE close capture; never reconstruct a Source context from equal DATA.',
        'Require exact genuine V2 selected reducing records, original Cover/trade/intent/Scope/family/side, actual captured fill tuple/orderID→CID join, original receipt/boot/time and complete all-selected query membership.',
        'All selected fills for this original trade are retained, including duplicate historical identities; no newest-row or one-child policy. Ambiguous/uncovered/foreign/missing original reception remains held.',
        'Candidate requires original Desk-issued CLOSING/UNKNOWN, genuine explicit-flat position, complete actual no-working-order/no-working-algo reads and original Guard/debt fences.',
        'Source never assigns reduced_quantity or replays the live reducer. For explicit-flat B2 ledger_quantity=0 may be a DATA expectation only: original supplier must derive moved via actual fill evidence and require moved.open_quantity==0 BEFORE original reconcile. Partial/uncovered reductions refuse.',
    ],
    'physical': [
        'One existing sorted actual Cover-lock union and unchanged actual retained completion Task. Original supplier stages real fill+reconcile exactly once; source prevalidation precedes any effect.',
        'Original OMS prepares and writes the complete all-selected system query plus exact original financial/PnL/fee effects; no second financial reducer, lifecycle or reserved entry donation.',
        'New Store primitive derives refs from actual same-Writer FULL rows AFTER original OMS effects and BEFORE B: OMS_SYSTEM_QUERY_FILL_RECORDED, native FillRow, DISPATCH_EVIDENCE current cause, SYSTEM_ORDER_SNAPSHOT_V2 QUERY, original query order/outbox and original reception note.',
        'Use the already delivered strict ownership SYSTEM grammar as the causal contract. Exact reuse seam for a pending-Writer helper needs explicit node release before implementation; never bypass it with action allowlisting or claim a universal outbox pair.',
        'Distinct closed B2 record retains original fill evidence + actual physical refs and complete before/final images; old B1 and original five-field full marker stay exact.',
        'B2 must share the exact first subsequent finalized FULL marker with its source metadata, all query/fill refs, parent A (if any) and financial roots. No cross-FULL reuse or donated audit sequence.',
        'Historical reader independently runs original fill reducer then reconcile for causal equality, validates immutable physical rows/ref/outbox/marker joins, and returns DATA only. No second live reduction.',
        'Original postCOMMIT receipt precedes final B install and one retirement. Observer cancel/revoke cannot release physical custody early; rollback or partial RAM failure keeps honest debt.',
    ],
    'controls_required': [
        'First genuine primary native TX1/TX2→query/fill→Cover→original Desk closing action→genuine SYSTEM query/fill/financial FULL→original FSM→B2 install/restore.',
        'Partial fill/uncovered remainder remains open; duplicate actual fill IDs do not reduce twice.',
        'Wrong trade/scope/side/opaque order or fill/CID alias, damaged receipt/snapshot/outbox, reordered or earlier-FULL refs refuse with no committed effect.',
        'Actual beforeimage/CAS and owner invalidation; preCOMMIT rollback and postCOMMIT observer cancellation preserve original physical custody/debt.',
        'Legacy B1/single/group/chain/FULL5 original inverse and genuinely affected native scope qualified, no blind old-GREEN replay.',
    ],
    'holds': ['Genuine Engine V2 producer/native Source healthy still UNRUN or blocked upstream; no readiness or phase claim.',
              'Exact Store pending-helper reuse and B2 final field list/primitive API require Root disposition before product edits.',
              'A real original closing-action uncertain boundary must be qualified; no fake signed response/SystemReport or invented CLOSING.'],
    'source_pins': pins,
}
target = Q / 'SYSTEM_TRADE_FILL_CLOSE_B2_PROPOSAL.json'
target.write_text(json.dumps(proposal, indent=2) + '\n', encoding='utf-8')
print('Saved source-only feature preflight/proposal; product unchanged.')
print('SHA256', hashlib.sha256(target.read_bytes()).hexdigest())
