import ast
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
p = Q / 'SYSTEM_STARTUP_CAUSAL_FIXTURE_ABI_E11.json'
assert not p.exists()
paths = ('src/trader/execution/engine.py', 'src/trader_domain/venue_models.py', 'src/trader_domain/binance_write.py', 'src/trader_domain/exec_ids.py', 'src/trader/store/journal_db.py', 'src/trader/sys/service/financial_owner.py', 'src/trader/sys/service/oms_runtime.py')
sources = {s: (W / s).read_text(encoding='utf-8') for s in paths}
for s in sources.values():
    ast.parse(s)
record = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'status': 'EXACT_SOURCE_ABI_READONLY_TEST_DESIGN_NOT_AUTHORED_NOT_RUN',
    'preflight': 'SYSTEM_STARTUP_NATIVE_RECOVERY_PREFLIGHT_E11.json SHA8c368e64e11fc2e27e903c3a7bc73993057eb8ed70e5e4bd3ff188e531606432',
    'source_hashes': {s: hashlib.sha256((W / s).read_bytes()).hexdigest() for s in paths},
    'exact_native_record_recipe': [
        'Build actual registered original ExecEngine with system=native._journal BEFORE actual ExecutionInputs.bind/seal. Do not call submit/submit_system and do not mutate _system/_users afterward. Pure _system_record does not set _submitted or send.',
        'Use actual CancelRequest(scope=actual actor writes.scope, key=InstrumentKey(scope.segment, actual fixture symbol), dispatch_key=DispatchKey("ti_" + format(index,"026X"), DispatchPurpose.CANCEL_ENTRY,0,0), client_id="entL00"+"0"*26, venue_order_id=None, store=OrderStore.ORDER). All six model fields explicitly supplied. Uppercase hexadecimal is a subset of original26 Crockford alphabet; dispatch keys are unique. Use actual USD_M BTCUSDT scope from original native fixture for first causal probe.',
        'CancelRequest requires exactly one target; original Binance builder additionally REFUSES venue-order-only cancel, so this recipe uses actual valid client target. Cancel kind does not create an order row. Repeated target across distinct historical NOT_SENT cancellation requests is declared DATA, not evidence of exchange order existence or send permission.',
        'Use original _SystemBinding(family=ContractFamily.CRYPTO_PERPETUAL,envelope=None,origin=GateOrigin.SYSTEM,trade_id=None,safety_exit=False). Actual _system_operation(cancel) validates CANCEL_ENTRY and yields ORDER_CANCEL; actual _system_envelope permits exactly None for cancel. Original Engine._system_record(operation,cancel,binding,actual monotonic deadline) uses actual _row WRITE_TABLE endpoint/build_write_request/encode/frame hash/original kernel boot and original acceptance bounds. Require returned DispatchRecord notNone; no invented SYNTHETIC endpoint/canonical JSON/hash.',
        'Seed20000 such historical records on actual same Writer under one actual FULL using original DbJournal.reserve_pending then original close_pending(state="NOT_SENT",outcome_class="NOT_SENT",exchange_id=None). Keep one separate original CREATED row and one original SENT row via reserve_pending/mark_sent_pending as actual recovery obligations. Original methods create audited dispatch/outbox truth without SQL-authorizer bypass. No hand-inserted counterfeit native machine/risk/receipt/financial root.',
        'Baseline unheld original scan should use actual SENT obligation and settled history so repeated original pre-submit scan is idempotent. Add CREATED obligation in a separate genuine fixture phase/control to assert actual never_sent path once; baseline must not accidentally settle the row intended as the subject. Actual returned() on genuinely empty journal is a separate positive zero-obligation control, distinct from missing report/failure.',
        'All data-volume setup remains outside2s subject watchdog; original shared FUNCTIONAL_JOURNAL_WAIT_MS remains functional budget. Actual first native preparation may expose setup/performance failures; preserve those and do not call them measured Core cause. No assumed fixture/native baseline GREEN from this design.'
    ],
    'no_blocking_precheck': {
        'blocking': 'OmsRuntime._check91-130 calls legacy store.core_writer122 and actual writer.call130; OMS/publication properties invoke it. Worker only for this seam. This is actual source trace, not another completed native measurement.',
        'metadata': 'FinancialOwner._check70-100 checks original raw runtime._core/writer._closed/Clock/settings/native financial identities and original retained operations without owner.call. Existing AsyncOmsRuntime.check_available uses this metadata pattern. Actual native_composition only calls check_available and returns existing native; do not replace it with native.oms/publication or native._check on Core.',
        'actor': 'Actual Core Task checks through runtime._users/current actor/sealed registry and NativeOrderRecords.check_engine remain on Core. Worker does not call asyncio.current_task/owns_recovery or synthesize Task ownership.'
    },
    'lease': 'Proposal only: NEW whole tests/unit/service/test_system_startup_recovery.py is smallest standalone causal test lease, using exact original constructors and fixture DATA. No existing helper/body needs modification. Root must claim/release before any file creation; no product edit before actual original causal result and judged baseline.',
    'native': 'UNRUN; Docker/router0 during ClaudeTRAIN7',
    'limits': 'Static source/AST/grammar inspection only. No actual model import/construction, tests, native SQL, network/effect/signing, source/test/doc edits or new memory/tree/branch.'
}
p.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(str(p))
print('SHA256', hashlib.sha256(p.read_bytes()).hexdigest())
