from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-plans')
HEAD = 'c1d051b4ce51e2137d273a7d11231ef8af4281cc'
CARRIER = '33a889fa2e5cc26dab8f65933392667fa8deed47'


def blob(ref: str, path: str) -> bytes:
    return subprocess.check_output(['git', 'show', ref + ':' + path], cwd=W)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


refs = {
    'tests/unit/risk/test_native_paper_entry_kernel.py': ['_entry_data'],
    'tests/unit/risk/test_paper_native_issuer.py': ['_native_decision_calculation_data', '_paper_graph_data', '_source'],
    'src/trader/risk/native_paper.py': ['prepare_native_paper_entry', 'prepare_native_paper_decision', 'encode_paper_step', 'replay_paper_step'],
    'src/trader/risk/memory_store.py': ['_replayed_context', '_executable_context_kernel'],
    'src/trader/risk/durable_state.py': ['_prepare_book_step'],
}
nodes = {}
for path, names in refs.items():
    raw = blob(HEAD, path)
    assert raw == blob(CARRIER, path), ('carrier supplier mismatch', path)
    tree = ast.parse(raw.decode('utf-8'))
    for name in names:
        node = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
        nodes[path + '::' + name] = {
            'line': node.lineno, 'end_line': node.end_lineno,
            'AST_sha256': sha(ast.dump(node, include_attributes=False).encode('utf-8')),
            'while_loops': sum(isinstance(n, ast.While) for n in ast.walk(node)),
            'direct_self_calls': sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name for n in ast.walk(node)),
        }
packet = {
    'grade': 'READONLY_STATIC_CPU_CONCERN_TRIAGE_NO_RUNTIME_POINT_MEASUREMENT',
    'utc': datetime.now(timezone.utc).isoformat(), 'source': HEAD, 'native_carrier_suppliers_verified_equal': CARRIER,
    'reported_observation_not_independently_measured_here': 'Root observed native pytest process1213 sustained99.9%CPU since21:10, no financial-case basetemp/terminal failure yet.',
    'actual_source_anchors': nodes,
    'new_kernel_static_multiplicity': [
        '_entry_data is called by six collected cases: original-math1, duplicate1, changed-receipt1 and three detached-event variants. Last H1 trade-binding case does not call it.',
        'Each _entry_data repeats the existing _native_decision_calculation_data + prepare_native_paper_decision pair before ENTRY. The pair is already present in old test_native_paper_calculation_uses_original_context_cash_and_bounded_step_only and test_native_expiry_reuses_original_transition_without_new_decision_records; foreign-source variants reuse its setup too. Existing consumer source does not establish native performance evidence by itself.',
        'There are seven direct ENTRY calls across those six cases. The changed-receipt case refuses before the replay call; the other six execute one original _replayed_context each if earlier validation reaches it. No recursive ENTRY/replay loop is introduced.',
        'First kernel control also replays the resulting ledger-only step once. Original _prepare_book_step loops over step delta receipts/records, not an ever-growing new ENTRY loop.',
    ],
    'original_closed_call_chain': [
        'Fixture builds one PAPER state/root, invokes original context.replay/cited_record/reservation_spec_from_context and one reserve; no new owner/history scan or native workload loop.',
        'prepare_native_paper_decision invokes original _decision_parts, _replayed_context, executable reservation verification and original candidate/step encoding. New ENTRY reuses its retained receipt and invokes original _replayed_context once then original H1 lifecycle.',
        '_replayed_context decodes exact context then invokes context.replay once and compares canonical original answer. It does not call new ENTRY. encode_paper_step encodes/decode-validates an original bounded step; replay_paper_step calls original _prepare_book_step, not new ENTRY.',
    ],
    'disposition': 'NO_CONCRETE_NEW_NONTERMINATION_OR_UNBOUNDED_REPLAY_MULTIPLIER_IDENTIFIED; ACTUAL_HIGH_CPU_CAUSE_UNKNOWN',
    'limits': [
        'Finite repeated context serialization/replay and schema compilation may be expensive, but no timing/sample/current instruction pointer was measured here.',
        'Absence of basetemp/output does not prove whether process is importing, collecting or inside _entry_data/replay.',
        'No performance/caching/budget/guard remedy is justified by this static triage. Preserve current run/source and obtain actual bounded runtime causal point through Root if needed.',
        'Original integrated source CLOSED0 remains source-only; no native31/full actor/LIVE/default/phase claim.',
    ],
    'actions': {'imports_or_tests': False, 'native_or_new_diagnostic': False, 'SSH_or_signaling': False, 'tracked_source_edits': False},
}
out = Q / 'RECON_NATIVE31_CPU_SOURCE_TRIAGE.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes())}, indent=2))
