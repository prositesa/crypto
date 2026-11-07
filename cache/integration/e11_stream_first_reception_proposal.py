import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1'
HEAD = 'aaf98729cc5e10d4fa8a7a95ccc410a68572917b'
def blob(path):
    return subprocess.check_output(['git', 'show', HEAD + ':' + path], cwd=R)
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def nodes(source):
    result = {}
    def visit(body, prefix=''):
        for node in body:
            if isinstance(node, ast.ClassDef):
                result[prefix + node.name] = node
                visit(node.body, prefix + node.name + '.')
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[prefix + node.name] = node
    visit(ast.parse(source).body)
    return result

HB = 'src/trader/adapters/base/sbox_verbs.py'
US = 'src/trader/adapters/base/user_stream.py'
BS = 'src/trader/adapters/binance/user_stream.py'
OR = 'src/trader/sys/service/oms_runtime.py'
RI = 'src/trader/sys/service/runtime_inputs.py'
EB = 'src/trader/sys/service/execution_bootstrap.py'
RC = 'src/trader/store/repos/recon_runtime.py'
SO = 'src/trader/sys/service/recon_runtime.py'
OJ = 'src/trader/store/journal_db.py'
OM = 'src/trader/execution/oms.py'
EV = 'src/trader_domain/user_events.py'
EN = 'src/trader/execution/engine.py'
RE = 'src/trader/recon/recon.py'
PATHS = [HB, US, BS, OR, RI, EB, RC, SO, OJ, OM, EV, EN, RE,
    'src/trader_domain/exec_journal.py', 'src/trader/store/repos/models.py',
    'src/trader/sys/service/financial_owner.py', 'src/trader/sys/service/order_records.py',
    'src/trader/sys/service/sbox_channel.py', 'src/trader/sys/venues/registry.py',
    'src/trader/execution/protection.py', 'tests/unit/adapters/binance/test_user_stream.py']
RAW = {path: blob(path) for path in PATHS}
AST = {path: nodes(raw.decode('utf-8')) for path, raw in RAW.items()}
def anchor(path, name):
    node = AST[path][name]
    return dict(head=HEAD, path=path, node=name, line=node.lineno,
        end_line=node.end_lineno, file_sha256=sha(RAW[path]),
        ast_sha256=sha(ast.dump(node, include_attributes=False).encode('utf-8')))

packet = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'owner': '/root/e11_takeover SAME E11 production prerequisites; Root coordinates, no Claude task',
    'status': 'PROPOSED_PRECISE_ADDITIVE_ABI_ONLY_NO_SOURCE_LEASE_NO_NATIVE_ACCEPTANCE',
    'head': HEAD, 'product': 'b27903ee021bc969a12e50632b27d88b82734f4c',
    'scope': 'Reuse P5 E9/E13/E17/AMENDMENT5 plan9d693939 +brain48baab EXTERNAL-COMPONENTS qualification; no plan remap or second execution/risk/Store authority.',
    'chosen_delta': 'Genuine raw ingress plus original parsed-event witness; concrete native event consumer; immutable input DATA FULL A before original unmodified OMS financial effect FULL B. No same-FULL/atomicity claim. Keep EventStamp/OrderEventRow/Journal/OMS payload schemas and original reducers unchanged.',
    'source_trace': [], 'id_mapping': {}, 'leases': [], 'abi': {},
    'controls': [], 'open_decisions': [],
}

fields = [node.target.id for node in AST[EV]['EventStamp'].body
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)]
assert fields == ['scope', 'received_mono_ns', 'received_utc_ns', 'event_time_ms', 'transaction_time_ms']
packet['measured_gap'] = {
    'grade': 'EXACT_SOURCE_CAPABILITY_GAP_NOT_A_NATIVE_FAILURE_RESULT',
    'EventStamp_fields': fields,
    'facts': [
        'Native _PurposeLink.receive returns one complete peer-checked relay body. Capture first CORE full-body receive immediately at its original return, before relay decode/fanout; do not claim first packet/exchange/SafeBox ingress.',
        'StreamHub._read currently decodes then fans the same StreamItem to subscription queues without raw receive time. Relayed._frame stamps mono/UTC later after dequeue, so simply appending a boot field would preserve a late timestamp.',
        'Actual Relayed lifetime is subscription identity/revision/epoch, not kernel boot. Current Source STREAM reader correctly preserves bootNone. A supplied EventStamp cannot mint a native reception.',
        'Sealed aaf actual multi-actor AsyncOmsRuntime.observed already supports STREAM partial/filled through FinancialOwner.fill. Engine _settle_observed only supplies REST; Recon.on_event only schedules hints.',
        'ProductionExecutionBootstrap creates THE StreamHub with NativeReadOpener purpose stream.attach, but no concrete native production caller drives RelayedUserStream.events. Legacy VenueStream.open Protocol is not a native consumer by shape.',
    ],
}
for path, name in [(HB, 'StreamHub._read'), (HB, 'StreamHub._dispatch'),
    (HB, 'HubSubscription.put'), (US, 'RelayedUserStream._frame'),
    (US, 'RelayedUserStream._tag'), (US, 'RelayedUserStream.events'),
    (EV, 'EventStamp'), (RE, 'Recon.on_event'), (EN, 'ExecEngine._settle_observed'),
    (OR, 'AsyncOmsRuntime.observed'), (RC, 'NativeReconRepository._fill_observation_owned')]:
    packet['source_trace'].append(anchor(path, name))

packet['id_mapping'] = {
    'E': 'Exact note_payload(actual DispatchKey, original OrderEvidence(source=STREAM,event=exact parsed OrderEvent,observed_mono_ns=event.stamp.received_mono_ns)).',
    'evidence_hash': 'content_hash(loads_strict(E))',
    'OrderEventRow.event_id': 'content_hash({dk: key_text(actual DispatchKey), evidence: loads_strict(E)}) -- exact journal_db573-577; do not hash only raw frame or venue trade id.',
    'OrderEventRow': 'Exact original dispatch_key/client_id/book/venue_id/venue/symbol/source=STREAM/event_kind=OrderEvidence/evidence_json=E ASCII/evidence_hash. ts_utc_ns is WRITE time, not first receive. No new received_boot column or historical rewrite.',
    'order_event_audit': 'Original DISPATCH_EVIDENCE action with exact row effect_hash/after, original origin/execution.db_journal/book and actual order_event.audit_seq (journal_db601-608).',
    'actual_fresh_STREAM_fill': 'FillRow.audit_seq identifies OMS_FILL_RECORDED with original _fill_payload(table,key,after,effect_hash), dispatch_key/effects/order. Its exact one ORDER_PARTIAL_FILL or ORDER_FILLED outbox has same audit_seq/payload. Existing STREAM payload has NO cause_event_id field.',
    'fresh_cause': 'OMS._fill_pending notes original evidence then _commit_new_fill records fill. Source AST indicates DISPATCH_EVIDENCE then OMS_FILL_RECORDED audit adjacency; actual native control MUST confirm before receiver uses it. Preserve original reservation event id/evidence hash and financial completion, not a guessed payload field.',
    'QUERY_first_effect': 'Buffered STREAM can be received/parsed before FULL QUERY records fill but delivered only at S10. Duplicate STREAM path emits no new order_event. Validate actual OMS_QUERY_FILL_RECORDED/query_event_id/query_evidence_json/reception/outbox using original QUERY reader; retain that actual cause separately from earliest genuine STREAM input. Never fabricate STREAM row or rebook ledger.',
    'raw_time': 'Actual Hub Clock mono/UTC from complete body return, propagated through original decoder before queue delay. Never E/T/order_trade_time, OrderEventRow.ts_utc_ns, FillRow.ts_utc_ns, sent time, handler _now, current boot or matching DTO/hash alone.',
}
packet['abi'] = {
    'private_adapter_birth': {
        'types': 'NEW private init=False frozen identity-based _HubFrameReception and _StreamEventReception. Actual original _read/_frame paths mint; lookup on supplied item/event NEVER mints.',
        'hub_fields': ['actual Hub/Clock/link/read Task/connection identity', 'actual original StreamItem object +raw frame SHA256', 'received_mono_ns/received_utc_ns captured once before decode/fanout'],
        'event_fields': ['exact original decoder/parsed event reference and row index', 'original hub receipt', 'actual subscription lifetime/dequeue revision/gap epoch', 'actual original generator iteration Task'],
        'storage': 'id-keyed registry with checked weakref identity, not value-equal WeakKeyDictionary; no global strong owner cycles. StreamItem may add weakref_slot=True only, retaining existing 3 fields/equality/wire decode. Historical/manual _frame DATA cannot get native birth proof.',
        'pending': 'Bounded lookup-only parsed-reception queue/signal, independent of original delivery buffer. Already authenticated parsed birth notes survive discarded delivery/gap/observer loss until actual Source flush; queue overflow remains explicit GAP/hold, never later time renewal.',
    },
    'native_consumer': {
        'type': 'NEW concrete NativeStreamReceptionSource in src/trader/sys/service/native_stream_reception.py, implementing existing native VenueStream.open lifecycle.',
        'creation': 'Only original completed ProductionExecutionBootstrap/RuntimeInputs creates and binds it to actual returned inputs/execution. Add private completed-constructor owner witness with immutable actual settings/store/Clock/Hub/opener/factory pins and once-issued source binding. Validate actual returned retained input result, not mutable .inputs field or class shape alone. Original ctor replay/changed owners/same-owner remint fail.',
        'no_donation': 'No constructor(type,callbacks), generic installer, arbitrary stream mapping or callback proof. Source imports concrete same-layer originals; fake class shells, wrapped MethodType, modules/names or DTO flags are not provenance.',
        'tasks': 'Necessary original per-stream events()/anext I/O Task plus owning native consumer coordinator allowed by Root. At most one pending anext per stream, no per-event Task fanout, second ExecEngine/reducer/Risk loop, pool or asyncio.run worker.',
        'buffered_capture': 'Coordinator watches original parsed-reception signal while original anext waits for S10. It submits only exact private birth notes to existing actual Source independent reception flush. Do not wait until normal event delivery to retain first receive.',
        'boot': 'Capture protected native boot in existing startup worker before native stream start and match NativeOrderRecords._kernel_boot/real actor boots. No caller UUID/boot argument on EventStamp, no Core filesystem wait. Boot belongs to this original received event and original Clock, not merely a current machine.',
    },
    'native_runtime_port': {
        'methods': 'NEW bind_native_stream_source + enter_stream_received/leave_stream_received and closed stream_observed port; exact actual source/receipt/consumer Task/registered scope actor/native Writer checked before original observed.',
        'users': 'Use actual _users lifetime only through explicit native stream admission; DO NOT reuse enter_system or singleton task_engine fallback. No fixtures insert _users or register actor by supplied metadata.',
        'purpose': 'Observational PRIMARY STREAM settlement through original reducers/FinancialOwner. No SYSTEM recovery/effect permission, never_sent, send/resend/claim, private GET or entry authority.',
        'limits': 'NativeOrderRecords.order is PRIMARY-only. Do not widen it implicitly for system/protective/child/foreign orders. Other events remain original scoped hints and explicit producer debt. Legacy injected AsyncSettlement/VenueStream remains legacy.',
    },
    'closed_durable_DATA': {
        'session': ['format trader.native-stream-session.v1', 'actual issued source-session audit sequence', 'book/venue/segment', 'actual native factory boot +source config/registry hashes as DATA'],
        'input': ['format trader.native-stream-input.v1', 'session/open audit reference', 'actual scope/dispatch/client', 'raw frame SHA256, no unknown raw frame text', 'exact parsed event canonical JSON/hash', 'original raw mono/UTC and factory boot', 'connection ordinal/subscription revision/epoch as DATA', 'exact canonical E/evidence_hash/computed original event id', 'closed input id and actual audit/outbox reference'],
        'authority': 'Store helpers are DATA only; actual producer private witness must be authenticated before enqueue and original same Writer/dispatch/audit owner rechecked in callback. No Store->OMS/service/adapter imports. Matching row/hash/session is never runtime provenance.',
    },
    'physical_sequence': [
        'A: independently persist genuine input truth using original Writer FULL through existing Source reception flush. Before owning Source FULL QUERY effects, existing _wait_receptions must include all admitted STREAM notes. Do not wrap original financial fill in an outer transaction.',
        'B: explicit stream actor admission resolves actual indexed dispatch/client off-loop and calls original AsyncOmsRuntime.observed; existing FinancialOwner/native OMS performs its original FULL and financial frame installation.',
        'Receiver separately verifies original financial effect and authentic earliest input. Fresh STREAM effect and QUERY-first effect have distinct original cause joins. FULL A and B are NOT atomic and no same-FULL claim is made.',
    ],
}

def lease(path, node_list, owner, limits):
    packet['leases'].append(dict(path=path, proposed_nodes=node_list, current_owner=owner,
        status='ROOT_REVIEW_AND_EXPLICIT_FILE_NODE_LEASE_REQUIRED_NOT_GRANTED', limits=limits))
lease(HB, ['StreamHub._read birth stamp', 'StreamHub.run actual read Task/connection metadata',
    'HubSubscription.put/get queued identity witness', 'NEW private birth registry/lookup'],
    'Root shared adapter/foundation', 'Original wire decode, ping/silence/reconnect/fanout/revision/queue overflow order EXACT; no adapter->service/Store import.')
lease(US, ['_on_item/_frame/_fresh/_tag/_deliver additive identity propagation',
    'events actual iteration Task metadata', 'NEW bounded parsed birth queue/signal and lookup'],
    'Root shared adapter/foundation', 'No copied or moved decode/dedupe/gap/buffer/release algorithms, no event schema change or timestamp renewal; before any move/split Root judges H1-H5 baselines.')
lease('src/trader/sys/service/native_stream_reception.py', ['NEW concrete native source/open/consumer/strict actor receipt binding'],
    'Proposed disjoint E11 new module, unclaimed', 'Claim before any write. Genuine original native composition creates/binds it, no donated callback/wrapper authority or new execution loop/pool.')
lease(EB, ['__init__ completed-owner witness', '_restore_inputs/start_execution original returned-input/source bind',
    'revoke/_reap source physical disposal'], 'Root native factory',
    'Actual self.streams +original NativeReadOpener stream.attach +actual peer profile. No new credentials/key/transport/private GET.')
lease(RI, ['_start_execution actual complete source bind BEFORE VenueStart S4',
    '_quiesce/revoke original native consumer disposal', 'NEW private once-issued native source creation'],
    'Root; getter444 and SYSTEM work frozen/separate',
    'NO NativeMarketPlans/getter edit. Original actual SYSTEM recovery remains prerequisite before Source.start. Frozen cbeb test unchanged. Legacy injected stream protocol not implicitly native.')
lease(OR, ['NEW explicit native stream binding/admission/leave', 'NEW typed stream_observed calling ORIGINAL observed'],
    'Root E11/SYSTEM interface file', 'Do not reuse enter_system, widen PRIMARY order read, alter never_sent or fallback actor. Existing _reads/_acks/FinancialOwner retained pools only; Writer work off Core.')
lease('src/trader/store/repos/native_stream_reception.py', ['NEW closed native input/session DATA codecs and actual same-Writer append/read',
    'indexed actual dispatch.client_id lookup with original dispatch reconstruction'],
    'Proposed disjoint E11 new Store module, unclaimed',
    'Existing UNIQUE dispatch.client_id index supports bounded lookup. No full load_keys scan, schema migration, Store->OMS/service/adapter import, generic authority issuer or old journal change.')
lease(SO, ['NEW concrete capture_stream_inputs from private original witnesses',
    'existing pending/flush/wait lifetime extended for STREAM DATA', 'preFULL wait includes all admitted STREAM input notes'],
    'Active Recon PR156 author; explicit later node release needed',
    'Do not edit now. Reuse existing physical reception job/flush Task/pool; preserve QUERY OPEN1 and independent observer/physical ownership. No orphan note=>READY.')
lease(RC, ['_fill_observation_owned actual effect cause separated from earliest original input',
    'NEW strict STREAM-input cause reader beside unchanged historical STREAM branch'],
    'Active Recon PR156 author; explicit later release needed',
    'Old bootNone stays UNKNOWN; no cross-boot min(monotonic) or current boot donation. Source observed-census equality remedy is separate active author work.')

packet['crash_duplicate_epoch_cases'] = [
    ['Before A / A rollback', 'No confirmed input DATA and no B from the new port; queued/held truth remains, no ledger/boot authority.'],
    ['A committed, B absent/rollback', 'Orphan input retained as observed DATA only. No actual fill/financial effect => no fill-observation authority.'],
    ['B late COMMIT after observer cancellation', 'Original physical job and financial frame must finish/join. No second booking, fake rollback or cleanup success.'],
    ['Crash after B before acknowledgement', 'Recover exact A plus original B audit/outbox/financial evidence, never source runtime resurrection or LIVE permission.'],
    ['STREAM duplicate', 'Original _duplicate_fill reuses actual fill/effects. Keep earliest genuine input, never new ledger or renewed protection time.'],
    ['Buffered STREAM before QUERY first effect', 'A must flush independently during buffering and join original QUERY cause after original FULL; no fabricated STREAM order_event. If required pre-effect evidence is absent/too late, old unknown boot is not upgraded.'],
    ['Gap/reconnect/buffer drop', 'Preserve all original event ordering/dedupe/release semantics. Already authenticated birth metadata is independently retained; old lifetime never grants a new effect.'],
    ['Preparse dropped/undecoded raw item', 'No surviving attributable original event proof means UNKNOWN. Never claim a later replay timestamp was the original first raw receipt. Actual acceptance must prove no admitted metadata silently lost.'],
    ['Earlier None/foreign boot plus current receipt', 'No comparison of monotonic values across epochs, no later current boot repair. Historical unknown remains held for age-dependent restore.'],
    ['Copied DTO/hash/class shell/wrapper/ctor replay', 'No exact private original producer+completed owner+actor Task binding => reject before Writer/ledger. No shape/module/name/flags as origin.'],
]
packet['controls'] = [
    dict(id='SF-C1', target='Original source gap/timing causal preparation FIRST',
        required='Static missing field/callsite trace here. Prepare original real SystemClock Hub/Relayed queued-delay control before product delta; distinguish original transport DATA fixture from actual native peer/factory/ledger proof. No guessed native result.'),
    dict(id='SF-C2', target='Actual native positive PRIMARY once-ledger join',
        required='Original Bootstrap/RuntimeInputs/ExecutionFactory, two sealed real scope actors, original NativeReadOpener/actual native Linux socket peer fixture, real Store/Writer/FULL/FinancialOwner. Preserve raw receive boot/time and native fill once. No fake _users insertion/permission/Memory authority.'),
    dict(id='SF-C3', target='RealClock heldWriter/production rows',
        required='Long unified functional DB waits, actual held Writer+20k dispatch history and meaningful original watchdog/heartbeat; all SQL/owner checks off Core. Original budget/timing subjects unchanged; unconditional real job cleanup.'),
    dict(id='SF-C4', target='Buffered earlier ingress versus QUERY effect',
        required='Original parsed receipt while held, independent A commit, genuine FULL QUERY fill/cause, later S10 STREAM duplicate: same ledger effect, exact QUERY cause and earliest raw ingress. No synthetic STREAM row/deadline renewal.'),
    dict(id='SF-C5', target='Native rollback/crash/observer lifetime',
        required='A failure/orphan/B rollback/late COMMIT/cancel/quiesce/restart same+foreign boot; verify actual immutable financial/audit/outbox identities and retained debt, no observer-success inference.'),
    dict(id='SF-C6', target='Origin/scope/purpose negatives',
        required='Equal event copy/arbitrary historical EventStamp/current boot, fake actual-class Hub/source/factory shells, constructor replay/change-owner/same-owner remint, stolen receipt wrong Task/actor/scope/book/segment, legacy injected stream, unknown client/nonPRIMARY/child all reject typed native admission. SYSTEM/never_sent/resend untouched.'),
    dict(id='SF-C7', target='Original cause mapping validation',
        required='Exact journal event/hash/audit owner, actual fresh STREAM note->fill sequence and outbox; QUERY-first uses distinct original cause. Independently corrupt each field. Old absent sidecar remains bootNone. Shape/hash-only controls cannot become positive origin.'),
    dict(id='SF-C8', target='Affected original adapter invariants/resources',
        required='Original Binance buffer/release overlap/pre-gap/duplicate/reconnect/shared UM-CM/attribution plus Bybit/OKX shared-base dedupe. After real delta these are affected, reuse prior source evidence otherwise. Bound metadata/Tasks, pressure hold and native witness GC/no owner cycles.'),
]
packet['open_decisions'] = [
    'Root approves/rejects separate input DATA FULL A before original financial FULL B with explicit original Source preFULL wait. No atomicity claim. If native original cause relation cannot be established, obtain a separate narrow sameFULL marker lease, never invent old fields.',
    'Root reviews exact genuine completed Bootstrap/once-issued consumer owner witness and constructor replay/tombstone rules before any product hunk. No generic registration/type/callback donation.',
    'Root claims proposed new test tests/unit/service/test_native_stream_reception.py before authoring; no test/source file created. Original missing capability AST trace qualifies design, not native acceptance.',
    'Shared adapter/Bootstrap/RuntimeInputs/OMS node leases needed. Recon Source/Store files are active author-owned. UID10 files held and not touched. Getter444 and SYSTEMcbeb remain frozen.',
    'Actual input-barrier/first QUERY ledger semantics depends on original QUERY earliest-input OPEN1 remedy, not an alternate duplicated algorithm.',
]
packet['unchanged_readonly_files'] = [EN, OM, 'src/trader/execution/protection.py', EV,
    'src/trader_domain/exec_journal.py', OJ, 'src/trader/store/repos/models.py',
    'src/trader/risk/durable_repository.py', 'src/trader/store/repos/risk_publication.py']
packet['preserved_open_debts'] = [
    'Historical STREAM bootNone/initial first-cover age; no retroactive native stamp.',
    'Actual SYSTEM recovery before Source.start/VenueStart; frozen cbeb original causal UNRUN.',
    'Source restore observed-census timestamp equality OPEN1, separate author causal/remedy.',
    'QUERY earliest authenticated input versus actual later effect OPEN1, no duplicate workaround.',
    'Protection.on_algo_event late _now, opaque child and retired effect receiver remain separately owned; this PRIMARY port does not close them.',
    'All authoritative pregate/affected native/full/ARM/P0/current Root-UID/IMAGE/default runtime/release/deploy/full5+6 acceptance OPEN.',
]
packet['actions'] = 'READONLY own Git/AST +canonical ignored proposal only. No product/test edit, branch/worktree/memory, import, upstream code, provider/credential/network capture/install/native/Docker/router/deploy. Root owns claims/HANDOFF.'
packet['source_hashes'] = {path: sha(raw) for path, raw in RAW.items()}
packet['retained_prior_evidence'] = {
    name: sha((Q / name).read_bytes()) for name in ['FIRST_RECEPTION_BOOT_SOURCE_TRACE.json',
        'INDEPENDENT_GROUPED_RESTORE_REVIEW_E11.json']}
packet['source_trace'] += [anchor(OJ, 'DbJournal.note_pending'), anchor(OM, 'OMS._fill_pending'),
    anchor(OM, 'OMS._commit_new_fill'), anchor(OM, 'OMS._duplicate_fill'),
    anchor(OR, 'AsyncOmsRuntime._enter'), anchor(OR, 'AsyncOmsRuntime.task_engine')]
test_path = 'tests/unit/adapters/binance/test_user_stream.py'
packet['existing_affected_selectors'] = []
for name in ['test_events_are_buffered_until_the_full_run_releases_their_epoch_in_order',
    'test_a_frame_queued_while_release_runs_never_overtakes_the_buffer',
    'test_events_released_before_a_gap_are_delivered_before_it',
    'test_duplicates_of_a_session_overlap_are_dropped_and_order_is_kept',
    'test_an_unusable_frame_is_a_gap_and_a_lost_connection_reconnects',
    'test_both_segments_share_one_stream_connection_and_their_frames']:
    packet['existing_affected_selectors'].append(anchor(test_path, name)
        | dict(selector=test_path + '::' + name, status='SOURCE_ONLY_NOT_RUN'))
target = Q / 'STREAM_FIRST_RECEPTION_DELTA_PROPOSAL.json'
assert not target.exists()
target.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
assert json.loads(target.read_text(encoding='utf-8'))['head'] == HEAD
print('PATH', target)
print('SHA256', sha(target.read_bytes()))
print('STATUS', packet['status'])
print('PROPOSED_LEASE_PATHS', len(packet['leases']))
