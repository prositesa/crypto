import ast
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-live-runtime-inputs')
q = Path(__file__).parent
head = 'b626096b38dbdcd3af238d9e76c4754ac59c4133'
def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args])
assert git('rev-parse', 'HEAD').decode().strip() == head
paths = [
    'src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/execution_bootstrap.py',
    'src/trader/sys/service/sbox_channel.py', 'src/trader/risk/inputs.py',
    'src/trader/adapters/base/sbox_verbs.py', 'src/trader/adapters/binance/recon_reads.py',
    'src/trader/recon/recon.py', 'src/trader_domain/exec_machine.py',
    'src/trader/store/repos/order_machine.py', 'src/trader/store/repos/models.py',
    'src/trader/store/repos/base.py', 'src/trader/admin/ctl/clock_service.py',
]
pins = {}
for p in paths:
    raw = (root / p).read_bytes()
    assert raw == git('show', head + ':' + p), p
    pins[p] = hashlib.sha256(raw).hexdigest()
assert pins[paths[0]] == '4fd989bf93cc82a6a236ed5bf5aa5e361a226ec9e245d71b3ac8a3b79bb13a3c'
def cite(path, name):
    tree = ast.parse((root / path).read_text(encoding='utf-8'))
    nodes = [n for n in ast.walk(tree) if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert nodes, (path, name)
    return {'path': path, 'nodes': [{'name': n.name, 'line': n.lineno, 'end_line': n.end_lineno} for n in nodes], 'sha256': pins[path]}
report = {
    'status': 'READONLY_EXACT_SOURCE_CONTRACT_PROPOSAL_NO_SOURCE_LEASE',
    'uid_head': head, 'uid_tree': str(root), 'pins': pins,
    'coordination': 'UID confirms plans have no private reader injection; releases only inputs/origin retention. Projection/factory/staged nodes remain owned and unchanged.',
    'frontier1_actual_owner': {
        'present': [
            'ProductionExecutionBootstrap constructs its exact NativeImageChannelProfile, NativeReadOpener(purpose=gate.read), SboxGateReader and same Store Clock. stream.attach has a distinct opener; no pool/port is interchangeable.',
            'NativeBinanceProjection owns immutable per-segment BinanceReconReads mapping, same Store/financial/Settings/Clock and captured exact reader->SboxGateReader->NativeReadOpener->NativeImageChannelProfile graph. Its _check_reader already authenticates current refs; original bind verifies the actual Recon/Source mapping.',
            'RuntimeInputs._projections and actual registry ReconStartLane expose the same native projection/read graph once genuinely composed. VenueSources is RiskCollector read ports, NOT the BinanceReconReads injection.',
            'Original BinanceReconReads.positions result and position_facts once-only supplement can be consumed synchronously in the originating Task before another await; no conversion from Risk/Portfolio account DTO is needed.',
        ],
        'missing': [
            'NativeMarketPlans.__init__/inputs and current RuntimeInputs.execution_inputs callsite do not receive this native private read owner.',
            'The default finisher/complete composition remains unfinished; bootstrap.reads being constructed is not proof the correct actor projection is actually injected.',
        ],
        'proposed_consumed_abi': [
            'Pass the exact actor-book NativeBinanceProjection/read owner from RuntimeInputs._projections to NativeMarketPlans at the existing execution_inputs callsite. Root must explicitly supplement this node and the constructor; UID has not released them merely by releasing inputs/origin helpers.',
            'Validate exact projection class/ref and same Store/financial/Clock/Settings/book/segment; reuse original _check_reader before and after actual read awaits without editing any projection method or capture table.',
            'Use SAME original per-scope BinanceReconReads and its original positions/fills_since methods, SAME actual admitted Task and original inputs deadline_ns. No generic reader protocol, caller-ready flag, donated result, new pool/Task lane or separate authority.',
            'Keep original exact reader/result refs and native position parser supplement synchronously before combining/cloning/another await. Missing/duplicate actual position, bad scope/config, unknown/partial reads, failed cleanup or changed graph refuses context. Never synthesize VenuePosition zero.',
            'Retain this opaque native context with the original _planned/_origins entries until exact original take_dispatch_origin consumption or genuine physical retirement. Its serialized body is DATA, not native custody or Gate approval.',
        ],
        'cites': [cite('src/trader/sys/service/execution_bootstrap.py', 'ProductionExecutionBootstrap'), cite(paths[0], 'NativeBinanceProjection'), cite(paths[0], '_check_reader'), cite(paths[0], 'execution_inputs'), cite('src/trader/adapters/binance/recon_reads.py', 'positions'), cite('src/trader/adapters/binance/recon_reads.py', 'position_facts')],
    },
    'frontier2_actual_window': {
        'source_facts': [
            'Recon._segment computes since per InstrumentKey via _since_ms, actually calls fills_since(key, that_since, until_ms=None), then sets aggregate CapturedRead.cursor=str(min_since) across keys. It DOES NOT request every key from that aggregate minimum.',
            'Original _absence_cutoff requires facts.fills_cursor == original OrderRecord.fills_cursor; _absence_reads requires fully trustworthy matching scope/key/family/client, clear trades/open/history and unchanged original native position. ReadObservation is original completion metadata, not a fabricated EventStamp.',
            'BinanceReconReads.fills_since emits actual startTime/endTime, refuses >=TRADE_PAGE saturation/failed joins as partial, and returns None for unknown coverage. Until None uses that reader host-clock window endpoint, so the new context should retain explicit original chosen until as well as since rather than assume exchange-corrected coverage from a label.',
        ],
        'proposed_original_predispatch_cursor': [
            'A cursor becomes factual because it is the exact startTime used by an actual successful original fills_since request BEFORE this dispatch. It is not a latest trade id, inferred zero, aggregate minimum or a value invented after the result.',
            'One implementable non-default candidate is the existing actual bundle.exchange_time.signing_timestamp_ms() captured as a conservative exchange-time lower-bound before the pre-read. Original _OwnedExchangeTime uses actual owned offset minus actual uncertainty; this is not now-minus-a-convenient-duration and does not refresh a write deadline/horizon.',
            'Use the same actual owned clock source to choose an explicit original request upper endpoint; retain the exact since/until, native clock observation/boot/mono, result and Task. No new Clock policy/default/key or ownership claim is inferred. Root must approve this exact lower-bound use before source.',
            'The clock-derived candidate is only read-window DATA, never an actual SafeBox signing receipt. Before O17, require the persisted actual sent_exchange_ms and native mono/boot provenance to place the captured pre-read before that dispatch. Unknown/mismatch/rollback remains HELD; never restamp or shrink the horizon.',
            'An existing genuinely authenticated per-key cursor may alternatively supply since, but current plans have no such producer. _cursor_ms fallback/day/floor or aggregate metadata must not be donated as native context without its original actual request/provenance.',
        ],
        'later_absence_exact_window': [
            'Keep general recon aggregate reads unchanged for their current consumers. Never relabel aggregate packet.cursor to an individual stored order cursor merely to satisfy the original equality.',
            'For an eligible UNKNOWN, the genuine absence collector must issue original fills_since(key, exact_int_stored_cursor, until_ms=actual_cut, deadline_ns=owned_deadline) and corresponding covered orders_since. Deduplicate only truly identical (scope,key,cursor,cut) requests; do not combine differing per-order cursors into one supposedly exact receipt.',
            'Retain per-order requested-window metadata and exact original response/received time in a native pass-owned sidecar. Both negative by-ID observations must have authentic prior/current read provenance >= original cutoff and >=1s apart. Use original apply_evidence(AbsenceFacts), never a copied absence algorithm.',
            'Current SegmentReads has only ONE fills cursor and Source NativeQueryFillReception has no requested since/until; neither encodes these differing per-order windows. A closed typed per-order absence read row/sidecar and original Recon collector hook are genuinely missing. This adds src/trader/recon/recon.py to the later adoption candidate scope; no source lease is assumed.',
            'Per-key original read responses avoid the current multi-key aggregate min ambiguity and original _clear_trades/_clear_orders rejection of unrelated-key rows. If reusing a whole-scope complete read, its exact complete per-key projection must be explicitly proven, never drop contradictory matching rows.',
            'Original page/retention/window rejection, no row, partial, NO_READ_NEEDED, untrusted result, missing pre-context, unmatched cursor and foreign boot remain UNKNOWN/HELD. Do not widen the Binance predicate to other venues; MV18/other venue policies remain separate full5/6 obligations.',
        ],
        'cites': [cite('src/trader/recon/recon.py', '_since_ms'), cite('src/trader/recon/recon.py', '_segment'), cite('src/trader/adapters/binance/recon_reads.py', 'fills_since'), cite('src/trader/adapters/binance/recon_reads.py', '_window'), cite('src/trader_domain/exec_machine.py', '_absence_cutoff'), cite('src/trader_domain/exec_machine.py', '_absence_reads'), cite('src/trader/admin/ctl/clock_service.py', '_OwnedExchangeTime')],
    },
    'persistence_v2_preference': {
        'proposal': 'Explicit CLOSED trader.native-plan-origin.v2 with original six fields plus read_context_json; v1 exact six-field bytes/meaning and legacyNone remain unchanged.',
        'v2_exact_fields': ['format', 'approval_json', 'spec_json', 'facts_json', 'request_json', 'record_json', 'read_context_json'],
        'context_rule': 'Root must freeze its exact closed context body after the reader/window choice; it must bind actual scope/key/boot/native pre-position, exact read windows and original receipts, not caller proof flags.',
        'binding': 'Existing _fingerprint already covers complete origin_json. Persist through existing SAME TX1 execution.native.plan.origin envelope/hash and baseline_json, atomically with actual dispatch/reservation. New nonNone baseline fields require matching authenticated v2; old v1None remains absence-ineligible.',
        'actual_lookup_cost': 'Current _plan_origin_pending calls Audit.verify plus rows_with_prefix(execution.native.plan.) and validates every original origin/dispatch. There is NO direct plan-origin audit_seq column in OrderMachineRow. Native row audit_seq binds its after/effect hash separately. V2 avoids a SECOND new companion lookup/join/scan, not all existing prefix cost.',
        'no_false_cost_claim': 'No bounded/O(1) lookup or new production-read acceptance is claimed. No new SQL column/index, Store->Sys import, codec fallback or generic cache authority is assumed. Required original read-budget/physical worker debt remains explicit.',
        'companion_alternative': 'A separate context event would require a second full verified namespace/duplicate/join identity relation on key/request/native predecessor and more mixed-version failure cases. It is less minimal under current storage APIs unless a precise original indexed binding exists, which was not found.',
        'cites': [cite('src/trader/store/repos/order_machine.py', '_validated_plan_origin'), cite('src/trader/store/repos/order_machine.py', '_fingerprint'), cite('src/trader/store/repos/order_machine.py', '_plan_origin_pending'), cite('src/trader/store/repos/base.py', 'load_row')],
    },
    'scope_before_source': {
        'already_released_by_uid': ['NativeMarketPlans.inputs', 'necessary original origin-retention fields/helpers'],
        'still_needs_explicit_node_supplement': ['NativeMarketPlans.__init__ exact owner injection', 'RuntimeInputs.execution_inputs exact native owner callsite'],
        'preserve_readonly': ['NativeBinanceProjection all methods/state', 'staged/aggregate/finisher methods', 'SboxGateReader/NativeReadOpener protocol/ownership', 'existing reader parsers', 'SQL schema and original plan-origin v1'],
        'later_absence_collector_extra_file': 'src/trader/recon/recon.py and its exact whole runtime tests only after actual Root claim',
    },
    'native': 'No test imports, Docker, private target, credentials or native calls. Original d7 source18/facd17 remain UNRUN/HOLD.',
}
raw = (json.dumps(report, indent=2) + '\n').encode('utf-8')
(q / 'UID_CURRENT_READER_CURSOR_AND_ORIGIN_V2_PREFLIGHT.json').write_bytes(raw)
print(json.dumps({'sha256': hashlib.sha256(raw).hexdigest(), 'report': str(q / 'UID_CURRENT_READER_CURSOR_AND_ORIGIN_V2_PREFLIGHT.json'), 'uid_head': head}, indent=2))
