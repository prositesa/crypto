import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
S = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
OUT = Q / 'SYSTEM_STARTUP_NATIVE_RECOVERY_PREFLIGHT_E11.json'

def git(tree: Path, *args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=tree)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert not OUT.exists()
assert git(W, 'rev-parse', 'HEAD').decode().strip() == 'b9cfb0daf71cbaf79aa003b784ef7d8c08eef429'
assert not git(W, 'status', '--porcelain')
paths = ('src/trader/execution/engine.py', 'src/trader/sys/service/oms_runtime.py', 'src/trader/sys/service/order_records.py', 'src/trader/sys/service/runtime_inputs.py', 'src/trader/store/journal_db.py', 'src/trader/sys/service/retained_job.py')
inputs = {str(tree): {'head': git(tree, 'rev-parse', 'HEAD').decode().strip(), 'sha256': {p: sha((tree / p).read_bytes()) for p in paths}} for tree in (W, S)}
for p in ('src/trader/execution/engine.py', 'src/trader/sys/service/oms_runtime.py'):
    assert inputs[str(W)]['sha256'][p] == inputs[str(S)]['sha256'][p]
plan = R / '.cache/p5-design/PLAN.md'
assert sha(plan.read_bytes()) == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
catalogue = W / 'tests/hardening/h5/rows/exec.json'
rows = json.loads(catalogue.read_text(encoding='utf-8'))
if isinstance(rows, dict):
    rows = rows.get('rows', rows.get('mutations', []))
engine_rows = []
for row in rows:
    if not isinstance(row, dict):
        continue
    if 'src/trader/execution/engine.py' not in json.dumps(row):
        continue
    anchor = row.get('anchor')
    engine_rows.append({'id': row.get('id'), 'anchor_count': (W / 'src/trader/execution/engine.py').read_text(encoding='utf-8').count(anchor) if isinstance(anchor, str) else None})
record = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'status': 'READONLY_PREFLIGHT_AND_CAUSAL_DESIGN_ONLY_NO_LEASE_NO_NATIVE_NO_SOURCE_EDIT',
    'owner': 'Same E11/root actual5/6 prerequisite; b9 query branch and finalf1 PAPER review remain frozen. Root coordinates original Engine/OMS/Source owners before explicit source lease.',
    'proposal': str(Q / 'SYSTEM_STARTUP_RECOVERY_DELTA_PROPOSAL.json'),
    'inputs': inputs,
    'wrong_input_rejected': 'Canonical main32ab has older singleton Engine/OMS and no runtime_inputs/order_records files. Initial read-only discovery on canonical was rejected as implementation basis; path/index discovery refusals caused no file edits/import/native. Current design uses actual feature engine6b9085 and multiactor OMSd37b3d shared byte-exact b9/recon source.',
    'effective_spec': {'plan_sha256': sha(plan.read_bytes()), 'sections': 'P5 S3 lines892-901 CREATED withoutTX2->NOT_SENT, SENT->UNKNOWN before S4 streams/S5 REST; N2/N7 no resend, original attempt/horizon/settle; E11 original locks/ledger/idempotency and E13 full startup; AMENDMENT5 applies E0-E19/H1-H5 and keeps Core keyless, only SafeBox authenticated effects. RULES-PRECEDENCE Linux/router and later no-secret/no-LIVE amendments retained. A3 interim vault custody does not authorize Core exchange writes.', 'master': 'M20/21/24/58/65/66/73/84/85, later Linux/SafeBox/default scope decisions; this recovery is Store/SYSTEM obligation recovery, no new exchange permission.'},
    'actual_call_graph': [
        'ExecEngine.resume_system1094: actual settlement.enter_system(self) registers SAME calling Task and actual actor in AsyncOmsRuntime._users[task][2]; finally leave removes only actual actor/task depth.',
        'Actual Engine._resume_system1105: _submitted/missingledger refusal -> journal.load_keys -> purpose filter -> journal.record -> NativeOrderRecords.owns_recovery(actual Task/actor/fullscope) -> original per-instrument asyncio.Lock -> journal.dispatch_state -> CREATED original SystemLedger.never_sent, SENT original UNKNOWN_OUTCOME report. No sends/retries/REST.',
        'Actual DbJournal.load_keys621 performs SELECT dk then original load_row/_record for each row; record555/dispatch_state541 and never_sent434 all original _io122 -> same owner.call. never_sent original require_full/transaction/CAS closes CREATED only. These four blocking calls currently execute directly on Core in original reducer.',
        'Actual AsyncOmsRuntime: sealed _engine_actors/_engine_scopes, per-task actor _users; _reads RetainedJob plus private _NativeRead and actual worker-thread identity; no async recovery scan/state/SystemLedger primitive exists. NativeOrderRecords owns_recovery must remain on actual original Core Task, not worker.',
        'Existing task_engine has legacy singleton fallback. New recovery seam MUST require actual _users membership explicitly, never use fallback as recovery provenance. Existing _ports captures journal but omits _system; seam needs capture and recheck exact original same journal SystemLedger.',
        'RuntimeInputs.start_execution retains one internal _starting Task and awaits shield. Actual _start_execution binds/starts Source before VenueStart.run without any system resume. All actual actor recovery results must be retained before FIRST Source.start/VenueStart/write.'
    ],
    'smallest_seam': {
        'engine': 'Keep original public resume_system wrapper and original reducer/locks on same Task. Add explicit async journal recovery primitives to existing AsyncSettlement Protocol and await them only for actual async settlement; legacy no-settlement original synchronous path remains. Do not move/rename/split or copy reducer. Four primitives correspond one-for-one to original load_keys, record, dispatch_state and original ledger.never_sent; states/branches/report constructors remain original.',
        'runtime': 'Implement fixed explicit primitives on actual AsyncOmsRuntime using existing _reads pool/RetainedJob, extending its typed result arm with closed private recovery DATA rather than creating another Reader, new pool or cache authority. Private retained call captures actual original actor, originating Task, exact native journal/SystemLedger, key/record/scope and immutable callback operation. Before queueing on Core: require sealed exact actual actor map, _users[task][2] is actor, actor notsubmitted, borrowedStore/financial/native_journal/clock/machine identities and NativeOrderRecords.check_engine; original owns_recovery stays Core. Worker invokes fixed captured original DbJournal methods on exact journal, never caller callback/asyncio.run/new event loop/fake actor. Check captured method identities/current inputs rather than trusting name/shape.',
        'scope': 'load_keys and record preserve original globally enumerated DATA; original reducer purpose and fullscope owns_recovery decides which actor handles it. Effect primitive receives actual record, checks exact current actor scope before invoking original same-journal never_sent(key). SENT path never invokes never_sent or sends. Foreign scopes remain untouched.',
        'lifetime': 'Retain private recovery call/result context as long as _reads has physical/uncollected work or error. Timeout/cancel is held/unknown, never empty success. Existing availability/local-census/reap must cover recovery arm, join original pool before releasing borrowed Store. No unconditional context clear on observer exit; retain original raw error. _starting shielded task owns full sequential recovery; once failed it is not retried/renewed by another observer.',
        'budgets': 'Use existing registered exec.report_wait_ms/RetainedJob and actual original DbJournal timeout only, with each admitted callback fixed to its original captured observation cutoff. No new configuration TTL, exchange horizon, fixed guessed startup timeout, callback replay or deadline renewal after observer leaves. Source recovery failure keeps start/effects held; report budgeting does not grant venue authority.',
        'startup': 'After exact all-actor construction/seal and before FIRST source.start/VenueStart.run, validate exact sorted per-(venue_id,book,segment) registry/lane/desk coverage and same actual Engine/SystemLedger native ownership; await each original actor.resume_system() on RuntimeInputs._starting. Retain exact immutable actual SystemReport tuples by original actor/scope and relevant original journals; () is valid only after that actual scan returned zero obligations. Missing actor/result/exception/cancel remains unavailable. Source consumer captures exact original RuntimeInputs/runtime/actor/report lineage; no caller proof/readiness flag/value-only replacement.'
    },
    'lease_proposal_not_granted': {
        'first_test_only': 'Propose whole NEW tests/unit/service/test_system_startup_recovery.py for original causal control and explicit real native fixture. No original test/helper modifications required: use original concrete constructors/ExecutionInputs.bind and fixture DATA imports. Alternative narrow existing compose_records optional system fixture kwarg requires separate explicit helper hunk lease and inverse/default-behavior proof; do not mutate engine._system after registration.',
        'engine': 'src/trader/execution/engine.py ONLY AsyncSettlement recovery ABI +original _resume_system I/O awaits, reducer/locks/legacy path preserved. Requires Root coordination with actual Engine owner; no source release inferred.',
        'oms': 'src/trader/sys/service/oms_runtime.py ONLY typed retained recovery arm/fixed primitives, actual task/actor/system identity captures/checks and original read-pool physical cleanup/census; original unrelated claims/ack/financial algorithms read-only.',
        'startup': 'src/trader/sys/service/runtime_inputs.py ONLY original _start_execution/constructor fields/retention of exact actor reports before first Source start; outside current ctor/private-reader sixfile hunk lease and requires Root explicit release.',
        'source_consumer': 'src/trader/sys/service/recon_runtime.py actual NativeLocalStateSource startup/report-lineage binding is recon successor-owned. Agree exact ABI/lease with that owner; E11 does not edit it. No Store schema/journal/runtime.py edits are needed for this seam.',
        'affected_tests': 'Existing tests/unit/service/test_oms_runtime.py, test_order_records.py, test_runtime_inputs.py; tests/unit/execution/test_crash_points.py::test_cp4* three original SYSTEM recovery cases and tests/unit/recon/test_recovery.py; new actual lifecycle cases. Default pregate decides all-owner leg for exact final union, not this list alone.'
    },
    'original_causal_control_proposal': {
        'literal_selector': 'tests/unit/service/test_system_startup_recovery.py::test_original_system_resume_keeps_core_loop_live_while_full_writer_is_held',
        'clock_and_store': 'Actual SystemClock +original ExecutionStoreRuntime/WriterThread/native DurableRiskPublication, functional journal waits from tests.support.journal_wait; actual config/clock owner same object. Original HandoffRig(world,actual RiskEngine/native repository) can wrap these real owners, with declared world/plan/read DATA only and entries still unapproved. No ManualClock substitution/fake writer or fabricated restored permission.',
        'actor_construction': 'Actual NativeEntryAdmission/NativeOrderRecords, original native face with closed SignedVenueClient (zero bytes), StoreDispatchContexts, actual ExecEngine constructed with system=native._journal BEFORE ExecutionInputs.bind. Actual ExecutionInputs/ExecutionFactory native startup binds and seals actual actor/scopes. No direct _users insertion/actor stand-in or post-bind _system replacement.',
        'production_rows': 'Propose at least20000 real native dispatch rows built by original ExecEngine._system_record using actual SystemWrite models/WRITE_TABLE/builder and original DbJournal.reserve_pending inside one actual FULL; settled historical system rows can be closed through original close_pending in that FULL. Keep additional genuine SYSTEM CREATED/SENT rows in owned and foreign scopes. This exercises actual dispatch load_keys production-size path, not only unrelated audit rows. Do not use test_journal_model.make_record(seed>31): that helper has fixed32-character seed alphabet and synthetic endpoint, unsuitable without explicit controlled DATA qualification. Exact request construction fields must be read/validated against actual Setting/Cancel models and builder before authoring; no fixture authority inferred.',
        'baseline': 'Before hold, invoke same original resume_system on a valid pre-first-write actual actor and verify correct original reports/native states and unchanged sent counters. Repeated pre-submit scan is original idempotent behavior. CREATED coverage can be separate from held scan so baseline does not accidentally erase the target obligation. Setup/binding/type/collection refusal is not causal proof.',
        'hold_and_oracle': 'Hold actual same Writer in original FULL transaction on a dedicated test thread, before subject call; external Timer2s is subject-only emergency release, not functional DB wait. Start actual original Engine.resume_system Task and independent 1ms loop heartbeat. Require heartbeat progresses while hold remains/actual Writer future unfinished; after narrow async remedy require recovery Task still pending with actual _users Task/actor and retained callback owned. Original code expected watchdog fires because load_keys owner.call blocks Core. Record actual native result before any product fix; source trace proves other three primitives use same original blocking boundary but physical causal result is only what test reached.',
        'cleanup': 'Unconditionally release hold, cancel/join watchdog, await heartbeat, await/observe exact original recovery Task, leave actual users via original wrapper, owner.reap joins original read pool, inspect original native journal states and actual physical callback retirement off-loop, then Store close. No foreign process kill or reduced timeouts. No Docker/native during TRAIN7.',
        'postfix_semantics_needed': 'Actual () zero obligations vs missing report, exact scope coverage/foreign rows, CREATED->originalNOT_SENT once, SENT->UNKNOWN_OUTCOME and never resend, repeated before-write idempotence, after-submit refusal, actual Task ownership, observer cancellation/timeout retained callback +reap/error, class/owner/clock/system replacement refused. These are acceptance debt, not prepared/ran here.'
    },
    'hardening_disposition': {'actual_engine_h5_rows_static': engine_rows, 'policy': 'No product function move/rename/split is proposed, so do not invent a fresh blanket H1-H5 replay solely for that move rule. Actual Engine/source package/config inputs change: qualify exact existing H5 anchors and affected H3/Core boundaries and original recovery/native scopes under current default pregate before full gate. If author moves/splits reducer, mandatory full pre-move H1-H5 baseline applies. Historical1325 is pre-move/different inputs and cannot certify this capability. Root must judge/coordinate required current baseline after TRAIN7 release; no hardening/native executed by this preflight.'},
    'limits': 'READONLY source/AST/hash inspection and ignored canonical evidence only; no imports, tests, product/test/doc edits, native/Docker/router/network/effects or new project/memory/branch. All file leases/proposed selectors are proposals until Root explicitly grants and claim precedes edits.'
}
OUT.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
assert git(W, 'rev-parse', 'HEAD').decode().strip() == 'b9cfb0daf71cbaf79aa003b784ef7d8c08eef429'
assert not git(W, 'status', '--porcelain')
print(str(OUT))
print('SHA256', sha(OUT.read_bytes()))
print('READONLY; source lease absent; native0; engineH5rows', len(engine_rows))
