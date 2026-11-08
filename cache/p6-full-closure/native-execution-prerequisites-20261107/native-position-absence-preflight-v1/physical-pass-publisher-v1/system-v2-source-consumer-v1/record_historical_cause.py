from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
HEAD = '014b8459e9b384401fedcabf9b83794f8a7974c0'
raw_path = W / '.cache/linux-gate/ROOT-HISTORICAL-2FULL-014B-ARM/run-0001/router-pytest-A.log'
raw = raw_path.read_bytes()
text = raw.decode('utf-8')
assert '1 failed in 121.42s' in text and 'PROTECTION_NATIVE_CLOSE_LEDGER_CHANGED' in text
assert any(line.startswith('fills = ') and "...lized_pnl=Decimal('4')" in line for line in text.splitlines())
assert "revision=3" in text and 'before_sequence=66' in text
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == HEAD
nodes = {}
for path, names in {
    'src/trader/execution/protection.py': ['_prepare_native_recon_close'],
    'src/trader/sys/service/recon_runtime.py': ['_capture_native_close_contexts', '_capture_native_system_trade_fills', '_prepare_native_algo_batch', '_complete_native_algo_publication'],
}.items():
    data = subprocess.check_output(['git', 'show', HEAD + ':' + path], cwd=W)
    tree = ast.parse(data.decode('utf-8'))
    for name in names:
        node = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
        nodes[path + '::' + name] = {'line': node.lineno, 'AST_sha256': hashlib.sha256(ast.dump(node, include_attributes=False).encode('utf-8')).hexdigest()}
packet = {
    'grade': 'ACTUAL_NATIVE_ORIGINAL_SOURCE_CAUSAL_REFUSAL_NEW_HISTORICAL_FUNCTIONAL_GAP',
    'utc': datetime.now(timezone.utc).isoformat(), 'source': HEAD,
    'run': 'ROOT-HISTORICAL-2FULL-014B-ARM', 'native': 'RED1_0PASS_COMPLETE_121.42s',
    'source_identity': 'ROOT_REPORTED_OFFICIAL_CLEAN014B; own source/selector frozen at launch',
    'raw': {'path': str(raw_path), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)},
    'original_source_anchors': nodes,
    'observed_runtime_evidence': [
        'Actual exception at ProtectionDesk._prepare_native_recon_close line901, after original Source _validate_native_close_context accepted the issued current capture.',
        'Raw truncated current-context repr includes actual before order revision3 and audit sequence66; the truncated TradeFillEvidence repr shows the later reducing fill PnL4. Its complete field/cardinality values are not printed by pytest.',
        'Raw current protection evidence has ledger_quantity0. Original reducer is called before the unchanged ledger_quantity versus signed moved.open_quantity guard; that guard rejects.',
        'Original completion failure is retained and repeated during quiesce as the sole original retirement failure; cleanup is not a second product cause.',
    ],
    'fixture_qualification_from_immutable_control_flow': [
        'Final zero-position packet and its later fill are supplied only after original partial/nonflat recon.full returned and partial_cause completed its real Writer checks.',
        'Those preceding checks require actual oldFillRow2002 with half quantity, realizedPnL3.5/commission-0.01, real first subsequent FULL, matching actual financial digest, and original SYSTEM snapshot PARTIALLY_FILLED with half cumulative quantity.',
        'Exact one selected later fill is derived from the frozen complete packet plus original known-inventory filter after those successful predecessor checks; it is not claimed as a complete raw object dump.',
        'The final exception therefore reaches the intended later original Source/Desk boundary. Final closure, second-FULL SQL and once-only final-money assertions were not completed and are not passing evidence.',
    ],
    'source_cause': [
        'First nonflat pass publishes original financial/order/fill facts; current close producer intentionally does not stage a closed Cover for nonflat evidence.',
        '_capture_native_system_trade_fills excludes every identity already in actual physical inventory.fills. Old2002 is thus excluded even though its reduction was not adopted into this original Cover.',
        'Later current context includes only fresh2003. _capture_native_close_contexts sets ledger_quantity0 when system_fills is nonempty, but original trade_step has applied only the remaining half of the full reduction. The original protection ledger guard correctly refuses the leftover open quantity.',
    ],
    'disposition': 'GENUINE_MISSING_HISTORICAL_SOURCE_ADOPTION_PRODUCER; NOT_FIXTURE_SETUP_MISMATCH_AND_NOT_PROTECTION_GUARD_DEFECT',
    'cause_packet_preparation': 'Initial proof expected an untruncated repr field spelling; preserved tool AssertionError before any tracked write/commit. Corrected to the exact raw truncated prefix and explicitly separated observed fields from source-derived cardinality.',
    'not_authorized_or_inferred': [
        'No change to ledger_quantity or Protection guard, original FSM, oldB2 first-FULL causality, full5, financial accounting or30s.',
        'SQL-known or old audited fill DATA alone is not current Source query permission. Do not append all known fills, construct an old context or restamp old reception.',
        'Prior actual14 bounded passes remain qualified and are not replayed; whole Source/default/phase5/6 remainOPEN.',
        'No source repair, new API/schema/cache/codec, new native or historical authority has been issued by this cause packet.',
    ],
    'next': 'Publish precise Source/Store historical cause/current-read API and exact producer/caller nodes before Root source lease. Any older predecessor must come from the original validated history fold or another qualified immutable original supplier, not a donated before-row.',
}
out = Q / 'HISTORICAL_NATIVE_CAUSE_014B.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
HF = W / 'docs/HANDOFF.md'
handoff = HF.read_text(encoding='utf-8')
state = ('SOURCE_WIP product7f/adbe unchanged; actualpreviousNONE1+schema11+fault2=14distinctboundedPASS retained/no replay. '
         'NEW actualROOT-HISTORICAL-2FULL-014B-ARM terminalRED1/0PASS/CLEAN/complete121.42s; currentPG159/reviewUIDb623qualified exact014b/test9235 beforelaunch. '
         'HISTORICAL_NATIVE_CAUSE_014B linksraw: genuinepartialnonflat financialFULL +oldFillRow/snapshot/rootchecks reached, laterflat originalSource/Desk fails PROTECTION_NATIVE_CLOSE_LEDGER_CHANGED901 afteractualcontextvalidation. '
         'Source excludes oldSQL-known2002 notyetadoptedbyCover; onlyfresh2003 reaches originaltrade_step, leavingnonzero openqty versus issuedledger0. Guardprotects correctly; repeatedquiesce isSAMEretainedfailure, no cleanupfix. '
         'This measures missinghistoricalSourceproducer, not fixturemismatch/Protectionbug. Finalclose/secondFULL/finalonce-moneyasserts didnotcomplete. '
         'NEXT exacthistoricalSource/StoreAPI/proof proposal BEFOREanyproductlease/edit; no oldcontext/knownfill permission, no oldtime/bootrestamp, no ledger/30s/B2/full5/financial/FSMweakening. '
         'Rootownsdispatch; ownnative0. ParentENTRYcoherent5a2 fixedinputsourcequalificationCLOSED0b730, all7sourcesexact0679/currentcodec6e1; old31interrupted2outcomeswholeUNQUALIFIED/current38Root-owned/noverdict. '
         'Metadata16/STREAMbootUnknown/default/currentaffectedfullgates/mainmerge/release/phase5+6OPEN; normalSync86296LOCK_HELD retained/nooverride.')
prefixes = [
    'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:',
    '- **P5 E13/E17 native reconciliation runtime CURRENT:**',
    '| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |',
]
lines = handoff.splitlines(keepends=True)
for prefix in prefixes:
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) == 1
    lines[matches[0]] = prefix + ' ' + state + (' |' if prefix.startswith('|') else '') + '\n'
HF.write_text(''.join(lines), encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--name-only'], cwd=W).decode().splitlines() == ['docs/HANDOFF.md']
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'Record genuine prior-FULL SYSTEM close refusal and cause'], cwd=W, check=True)
carrier = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
subprocess.run(['git', 'push', 'origin', 'codex/p5-native-reconciliation-runtime'], cwd=W, check=True)
(Q / 'HISTORICAL_CAUSE_CARRIER.json').write_text(json.dumps({'head': carrier, 'tested': HEAD, 'only_HANDOFF_changed': True, 'product_and_test_unchanged': True, 'cause_sha256': hashlib.sha256(out.read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'cause_path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'carrier': carrier}, indent=2))
