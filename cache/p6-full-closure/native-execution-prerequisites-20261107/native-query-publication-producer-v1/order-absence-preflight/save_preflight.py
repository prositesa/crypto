import ast
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
project = Path('C:/Users/NSDAA/CRYPTO')
paths = [
    'src/trader_domain/recon_model.py', 'src/trader_domain/exec_machine.py',
    'src/trader_domain/exec_publication.py', 'src/trader_domain/exec_journal.py',
    'src/trader/recon/recon.py', 'src/trader/execution/oms.py',
    'src/trader/store/journal_db.py', 'src/trader/store/repos/order_machine.py',
    'src/trader/store/repos/recon_runtime.py', 'src/trader/store/repos/models.py', 'src/trader/store/repos/execution.py',
    'src/trader/sys/service/order_records.py', 'src/trader/sys/service/runtime_inputs.py',
    'src/trader/sys/service/recon_runtime.py', 'src/trader/adapters/binance/recon_reads.py',
    'tests/unit/execution/test_order_table.py', 'tests/unit/recon/test_quarantine.py',
    'tests/unit/recon/test_compare.py', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md',
]
pins = {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in paths}
def source(p):
    return (root / p).read_text(encoding='utf-8')
def node(p, name):
    return next(n for n in ast.walk(ast.parse(source(p))) if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
def cite(p, name):
    n = node(p, name)
    return {'path': p, 'node': name, 'line': n.lineno, 'end_line': n.end_lineno, 'source_sha256': pins[p]}
assert 'AbsenceFacts' not in source('src/trader_domain/recon_model.py')
constructor_sites = []
for p in (root / 'src').rglob('*.py'):
    for n in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
        if isinstance(n, ast.Call) and ((isinstance(n.func, ast.Name) and n.func.id == 'AbsenceFacts') or (isinstance(n.func, ast.Attribute) and n.func.attr == 'AbsenceFacts')):
            constructor_sites.append((p.relative_to(root).as_posix(), n.lineno))
assert constructor_sites == []
primary = source('src/trader/sys/service/order_records.py')
assert 'fills_cursor=None' in primary and 'pre_dispatch_position=None' in primary
plans = {p: hashlib.sha256((project / p).read_bytes()).hexdigest() for p in ('.cache/p5-design/PLAN.md', '.cache/mv-design/PLAN.md')}
stage_a = [
    'src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/order_records.py',
    'src/trader/store/repos/order_machine.py', 'tests/unit/service/test_runtime_inputs.py',
    'tests/unit/service/test_order_records.py', 'tests/unit/store/test_order_machine.py',
]
stage_b = [
    'src/trader_domain/recon_model.py', 'src/trader_domain/exec_publication.py',
    'src/trader/execution/oms.py', 'src/trader/store/repos/order_machine.py',
    'src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py',
    'tests/unit/recon/test_compare.py', 'tests/unit/recon/test_quarantine.py',
    'tests/unit/execution/test_native_query_reconciliation.py',
    'tests/unit/store/test_order_machine.py', 'tests/unit/service/test_native_recon_adoption.py',
]
report = {
    'status': 'READONLY_PREFLIGHT_NO_SOURCE_AUTHORIZATION',
    'source': 'd7cbc1f704ffb8eec262ffd9b3822f509f669a06',
    'doc_claim_head': '6a7f884c7', 'plan_pins': plans, 'source_pins': pins,
    'effective_primary': [
        {'plan': '.cache/p5-design/PLAN.md', 'lines': '692-693', 'contract': 'O17 requires UNKNOWN, original horizon/settle cutoff, two -2013 by-ID reads >=1s apart, open/history/trades clear and unchanged pre-dispatch position; O18 is the only late-positive terminal escape.'},
        {'plan': '.cache/p5-design/PLAN.md', 'lines': '802,816,865-867', 'contract': 'N8 entry quarantine keeps full reservation/freeze for60s+two stable reads; original stored sign horizon cannot be renewed; absence is evidence and late positives must be adopted/protected.'},
        {'plan': '.cache/p5-design/PLAN.md', 'lines': '2108,2114,2179', 'contract': 'AM4 venue-specific E2/E3, OKX fills/retention policy; S5-S8 per venue. AM5 owns writes/signing; historical SENT never becomes pre-boot NEVER_SENT.'},
        {'plan': '.cache/mv-design/PLAN.md', 'lines': '1544-1573', 'contract': 'MV18 OKX retention-aware absence remains independently required, not Binance -2013 applied globally.'},
    ],
    'confirmed_gaps': [
        'No production AbsenceFacts constructor exists; apply_evidence routes existing AbsenceFacts to private exec_machine._absence. There is no public apply_absence function.',
        'Actual recon_model._compare_order emits RC-D09 UNKNOWN and returns when no matching order exists. The optional original QUERY evidence sink does not create absence evidence.',
        'assess_absence_history yields HISTORY_CLEAR only and explicitly requires native E2 transition, working stores, position and quarantine consumers.',
        'Actual NativeOrderRecords.commit seeds fills_cursor=None and pre_dispatch_position=None. Native OrderMachine primary admission AND stored-history checks require these None; both are immutable baseline fields. They cannot be retrofilled after dispatch.',
        'NativeMarketPlans original retained dispatch origin holds approval/request/record bytes, not pre-dispatch position/fill-read custody. Existing async inputs(deadline_ns) is the consumed insertion point for genuine native reads, with the SAME caller deadline and no horizon renewal.',
        'ReconOrderData currently permits exact QUERY OrderEvidence only; no typed normal-order ABSENT publication row exists. No fake VenueOrder or STREAM should bridge it.',
        'DbJournal.note_pending already canonically supports AbsenceFacts and records event_kind=AbsenceFacts with source=None. Native machine advance annotation only permits OrderEvidence|LocalEvidence; full pending ABSENT consumer is missing.',
        'No production caller of start_quarantine/QuarantineSeed exists. QuarantineRow contains only generic identity/reason/state/report fields; it cannot reconstruct complete seed by itself. Existing checkpoint state codec can retain full original Quarantine DATA but needs a genuine audited row/checkpoint pending producer.',
        'O17 also requires actual intent FAILED. Native IntentRepository exposes receive/verdict/TX1 pending paths, but no actual native IntentRecord terminal/failed consumer was found. INTENT_FAILED effect DATA is not a persisted intent transition. Include a precise same-FULL intent consumer before claiming full O17.',
        'Native machine _advance_pending currently refuses foreign-boot evidence except the narrow original CREATED/NOT_SENT recovery. Do not weaken it for absence or compare a previous boot monotonic horizon to the current clock. Crossboot SENT reconciliation remains a separately explicit full5/6 prerequisite.',
    ],
    'reusable_originals': {
        'domain': [cite('src/trader_domain/exec_machine.py', n) for n in ('AbsenceFacts', '_absence_cutoff', '_two_not_found', '_absence_reads', '_absence', 'apply_evidence')],
        'recon': [cite('src/trader_domain/recon_model.py', n) for n in ('_compare_order', 'assess_absence_history', 'start_quarantine', 'quarantine_step', 'restart_quarantine', 'quarantine_pre_entry')],
        'native': [cite('src/trader/store/journal_db.py', 'note_pending'), cite('src/trader/store/repos/order_machine.py', '_advance_pending'), cite('src/trader/sys/service/recon_runtime.py', 'capture_pass'), cite('src/trader/recon/recon.py', '_ordered_history')],
    },
    'history_lifetime': [
        'Recon captures pass before _remember; _ordered_history is boot/coverage keyed, drops overlapping/reversed reads, and deque keeps stable_reads_required-1. It is in-memory read DATA, not independently persisted recovery authority.',
        'P6 captured-pass local retains judged previous_reads strongly; current original Task/read/account/Guard/projection/reception provenance is separate. Both negative by-ID responses must retain genuine prior/current read provenance through physical full-worker retirement; do not infer prior Source commit from _remember.',
        'ReadObservation and CapturedRead preserve original received mono/result. Required per-instrument subset must derive from complete original packet coverage, never interpret NO_READ_NEEDED, None, partial/page cap or missing position as empty/zero.',
        'BinanceReconReads.fills_since already refuses saturated TRADE_PAGE as partial and retains joins. Recon aggregate fills cursor is the actual requested earliest since string; it must match the originally captured pre-dispatch cursor, not a newly convenient value.',
    ],
    'smallest_first_consumed_goal': {
        'goal': 'Genuine pre-dispatch native position/fill context -> SAME existing TX1 immutable baseline and audited plan-origin binding. This is prerequisite to usable ABSENT, not an unused absence factory.',
        'proposed_paths': stage_a, 'count': len(stage_a), 'authorization': 'PROPOSAL ONLY; Root must coordinate current UID/P6 ownership before claim.',
        'abi': [
            'Within actual NativeMarketPlans.inputs(approved,key,deadline_ns), capture exact per-scope original native reader results/Task/Clock/boot/key and requested fill cursor before TX1. Reuse actual registered deadline; no new default/pool or copied credentials.',
            'Retain opaque native pre-dispatch context along with original planned dispatch origin. NativeOrderRecords consumes the SAME origin and constructs existing OrderRecord fields from the genuine original VenuePosition/cursor; no caller DTO as custody.',
            'Native OrderMachine validates this exact native context while creating baseline; preserve legacy/historical None rows as absence-ineligible. Persist full evidence in the existing audited plan-origin channel and baseline_json, without SQL schema/new event enums by assumption.',
            'Retain pre_fill_ids and original signed quantity for future original QuarantineSeed. No context can be obtained by rereading after send or restamping a historical read.',
        ],
        'engineering_items_before_source': ['Root must freeze exact private context serialization/old-origin compatibility after actual _validated_plan_origin closed codec review.', 'Actual native reader injection into NativeMarketPlans must use the existing venue owner; no merely supplied reader shape.', 'Missing native position/cursor remains explicit unavailable; no synthesized zero or relaxed baseline guard.'],
    },
    'next_absent_adoption_goal': {
        'proposed_paths': stage_b, 'count': len(stage_b), 'authorization': 'NOT CLAIMED; requires stageA and exact Root closed ABI approval.',
        'abi': [
            'Original comparator produces an exact separate absence selection tuple(before,after,AbsenceFacts) from native-bound previous/current read packets and existing apply_evidence. QUERY sink remains exact; a distinct typed ReconAbsenceData is proposed, not approved schema widening.',
            'Prepared native publication binds complete original facts, predecessor, original baseline context, actual two-read provenance and SAME Source pass. Source checks all native custody/read coverage before pending.',
            'OMS absence pending uses original note_pending, materializes truthful ABSENT order/intent-failed obligations and original quarantine seed while retaining full entry reservation/freeze. It never emits NOT_SENT/NEVER_SENT or a fictitious exchange receipt.',
            'Source commits quarantine/checkpoint/account/final marker in SAME FULL and original financial verification before machine advancement. No new transaction or provisional verification. Exact pending intent-failure producer requires original IntentRecord/TradeIntentRow trace before adding any extra file.',
            'Original quarantine_step/restart/pre-entry/late positive logic remains independent; create-only ABSENT is not full Q01-Q06 completion. No release from HISTORY_CLEAR or a generic row.'],
        'no_changes_needed_by_default': ['src/trader_domain/exec_machine.py original mathematics/predicate', 'src/trader_domain/exec_journal.py original AbsenceFacts serializer', 'SQL models/migrations', 'SafeBox/signing/venue write authority'],
    },
    'required_causals_before_acceptance': [
        'Native real TX1 persists actual supplied reader pre-context; missing/foreign/stale/replaced context refuses without retrofill; legacy None stays held.',
        'Two real captured by-ID negative reads, cutoff-1/cutoff, 1s separation boundary, current same boot/scope, all-orders containing cid and fills containing own trade prevent ABSENT.',
        'Changed pre-position exposure/config, missing/partial/saturated/NO_READ_NEEDED history, cursor mismatch and stale previous-read provenance remain held.',
        'Real SAME FULL row/evidence/quarantine/financial/machine/final marker rollback at each boundary; no entry reservation release on ABSENT.',
        'Original60s+two stable reads and restart rules; late matching QUERY/STREAM leaves ABSENT only by existing O18 and protects actual fill, no resend.',
    ],
    'complete_initial_o17_scope_note': {
        'additional_existing_producer_path': 'src/trader/store/repos/execution.py',
        'reason': 'Same FULL native intent FAILED requires a genuine consumer, not an effect label. Existing stageB whole native QUERY test can assert its actual row and rollback with the order/quarantine.',
        'combined_existing_paths': sorted(set(stage_a + stage_b + ['src/trader/store/repos/execution.py'])),
        'count': len(set(stage_a + stage_b + ['src/trader/store/repos/execution.py'])),
        'ownership': 'Proposal only. Root must coordinate UID runtime_inputs, P6 Source/native Store and E11 OMS/machine work; no author takeover or edit permission inferred.',
    },
    'native': 'No new tests/import execution/Docker/target calls in this read-only preflight. Historical d7 native18 HOLD; facd17 UNRUN.',
    'scope_limit': 'Initial bounded Binance reservation-bound PRIMARY path is not whole multi-venue/System/ALGO/PAPER/5/6 acceptance. Those are required prerequisites, not waived later-phase work.',
}
(q / 'ABSENT_ORDER_PRODUCER_PREFLIGHT.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'report': str(q / 'ABSENT_ORDER_PRODUCER_PREFLIGHT.json'), 'sha256': hashlib.sha256((q / 'ABSENT_ORDER_PRODUCER_PREFLIGHT.json').read_bytes()).hexdigest(), 'stage_a_paths': len(stage_a), 'stage_b_candidate_paths': len(stage_b), 'production_absence_constructors': constructor_sites}, indent=2))
