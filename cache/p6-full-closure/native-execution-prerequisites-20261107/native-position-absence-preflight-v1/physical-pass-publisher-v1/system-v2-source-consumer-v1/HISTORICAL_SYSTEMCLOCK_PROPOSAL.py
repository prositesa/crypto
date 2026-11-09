"""Read-only original-helper qualification; no imports of product or tests."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
def sha(b): return hashlib.sha256(b).hexdigest()
def git(*args): return subprocess.check_output(['git', '-C', str(W), *args]).decode('utf-8').strip()
spec = {
    'tests/unit/store/test_order_machine.py': ['native_machine_risk'],
    'tests/unit/service/test_binance_capabilities.py': ['_native_parts'],
    'tests/unit/service/test_native_recon_absence_receiver.py': ['_receiver'],
    'tests/unit/service/test_native_system_query_receiver.py': ['_seed_native_primary_history', '_reopen_native_source_history', '_historical_system_receiver'],
    'tests/unit/binance_read/scripted.py': ['send'],
    'tests/unit/sys/venues/mv21_support.py': ['make_world'],
    'src/trader/admin/ctl/market_real_wiring.py': ['wait_until'],
}
pins = []
for rel, names in spec.items():
    p = W / rel
    tree = ast.parse(p.read_text(encoding='utf-8'))
    for name in names:
        nodes = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
        assert len(nodes) == 1, (rel, name)
        n = nodes[0]
        pins.append({'file': rel, 'file_sha256': sha(p.read_bytes()), 'node': name, 'line': n.lineno, 'node_ast_sha256': sha(ast.dump(n, include_attributes=False).encode('utf-8'))})
receiver = (W/'tests/unit/service/test_native_recon_absence_receiver.py').read_text(encoding='utf-8')
assert 'assert type(clock) is ManualClock' in receiver
assert 'data = make_world(clock=clock, book=RiskBook.LIVE)' in receiver
scripted = (W/'tests/unit/binance_read/scripted.py').read_text(encoding='utf-8')
assert 'advance_ns' in scripted
manual_seed = (W/'tests/unit/service/test_native_system_query_receiver.py').read_text(encoding='utf-8')
assert 'clock.advance_ns(START_MONO)' in manual_seed
assert 'deadline_ns=DEADLINE' in manual_seed
source = (W/'src/trader/store/repos/recon_runtime.py').read_text(encoding='utf-8')
errors = ['RECON_HISTORY_CLOSE_PRIOR_INTERVAL_CHANGED', 'RECON_HISTORY_CLOSE_PHYSICAL_FILL_CHANGED', 'RECON_HISTORY_CLOSE_FIRST_RECEPTION_CHANGED']
assert all(e in source for e in errors)
packet = {
  'grade': 'READONLY_PRECISE_TEST_HELPER_PROPOSAL_NOT_AUTHORED_NOT_NATIVE',
  'head': git('rev-parse', 'HEAD'),
  'product': '4404; no product helper/Clock type/permission/deadline/schema/math change proposed',
  'effective_scope': 'Existing P5 current mixed historical Source156 plus actual SystemClock performance evidence; all current plan/amendment inputs held from current PG. No default/LIVE/phase acceptance.',
  'original_helper_pins': pins,
  'why_not_clock_swap': [
      'Original seed opens ManualClock from its first Writer and advances synthetic absolute monotonic origin; persisted history cannot be reinterpreted under SystemClock.',
      'Original public transport calls ManualClock.advance_ns even for zero link delay; VirtualWaiter needs virtual driving.',
      'Original receiver make_world advances its supplied clock; a SystemClock must not be passed to that virtual helper.',
      'Original risk World is fixed 2026-10-10 DATA; fresh test declarations must exist before initial risk/Engine seed rather than restamping durable facts.',
  ],
  'requested_testonly_nodes': [
      {'file': 'tests/unit/store/test_order_machine.py', 'node': 'native_machine_risk', 'delta': 'Optional concrete fixture_clock:SystemClock|None and fixture_world:World|None only. Default None keeps old live_world()/ManualClock exactly. New path starts SAME original store/financial/initial declared-state transition with actual SystemClock from first write. Original establish_restored call occurs once at initial fixture construction only; no restore replay.'},
      {'file': 'tests/unit/service/test_binance_capabilities.py', 'node': '_native_parts', 'delta': 'Preserve old ManualClock branch exactly; actual SystemClock branch uses NEW concrete test DATA transport and original AsyncioWaiter. Original restore job/Source/Hub/risk listing/registry/parser/cleanup stay unchanged. No donated clock service, result or owner.'},
      {'file': 'tests/unit/service/test_native_recon_absence_receiver.py', 'node': '_receiver', 'delta': 'Preserve old default path. Only preopened actual SystemClock store selects same NEW test transport plus AsyncioWaiter. Virtual stage-spec World remains isolated declared DATA on its own ManualClock (never the real store Clock), registry itself uses actual SystemClock; external VenueStart remains original deny-only. Actual bundle/native TimeService, Source startup/recovery/projection/Guard/private parsing/FULL remain original.'},
      {'file': 'tests/support/recon_real_clock.py', 'node': 'NEW whole concrete test support module', 'delta': 'SystemClockReadDataTransport: original-shaped business HTTP responses with real send/receive time; .send never advances/steps Clock. No product callback/Owner/Clock approval. NEW _declared_world_at builds all fresh closed timestamped input/Guard declarations before initial Store/Engine use, preserving numeric policy/economics/TTLs/strict codecs. Explicit typed field list required before edit; no generic recursive restamper or existing persisted record rewrite.'},
      {'file': 'tests/unit/service/test_native_system_history_real_clock.py', 'node': 'NEW whole actual-source test module', 'delta': 'NEW typed SystemClock history/seed/reopen/Source procedure using original native producer operations, not invocation/wrapping of the passed ONE. SAME initial Clock/SQLite/current actual kernel boot through original close/reopen; actual TX1/TX2 and lost original send observation, original query/fill/firstCover/Desk closing/SYSTEM original issuer, prior and current physical FULL.'},
  ],
  'caller_and_source_budgets': {
      'entry_seed': 'Derive original synthetic helper duration DEADLINE-START_MONO (1s) from actual SystemClock immediately before original submit. Never reuse absolute12e9 and never enlarge to force seed success. If this refuses, preserve fixture frontier; no B3 timing claim.',
      'source_full': 'Original 30s and all retained completion/Writer/audit/guard checks unchanged. Measure actual SystemClock/perf_counter around original FULL; do not freeze or move production Clock.',
      'journal': 'Existing FUNCTIONAL_JOURNAL_WAIT_MS for functional database work, not deadline-subject changes.',
  },
  'dispatch_order': ['NEW actual whole Source N=1 FIRST ONLY; real prior partial FULL then fresh final FULL/physical B3 once, all original money/custody/fill identities', 'Only after N1 genuinely passes: four strict single-field historical reference negatives on actual Source-backed persisted data', 'Only after N1/hostile evidence qualifies: explicit16 then128 genuine nonempty SYSTEM query/fill causes; not20k unrelated audit records'],
  'hostile_cases': [
      {'field': 'first_full_marker_sequence', 'damage': 'Actual current marker sequence instead of immutable prior marker', 'error': errors[0]},
      {'field': 'first_full_marker_row_hash', 'damage': 'Another genuine marker hash only', 'error': errors[0]},
      {'field': 'history.query_row_hash', 'damage': 'Another actual original audit row hash only', 'error': errors[1]},
      {'field': 'reception_sequence', 'damage': 'Another genuine EARLIER fill note below original event; not current later note that would hit shape refusal', 'error': errors[2]},
  ],
  'hostile_oracle': 'Actual Source-produced baseline accepted first. Real same-Writer original pending reader, exact intended closed guard/site; SQL/audit/head/financial/outbox/total_changes unchanged. No generic raises, new authority, corruption of persisted DB, fake ReadSet or donated callback. Confirm exact original code order before authoring mutation.',
  'still_open': ['Exact complete fresh test DATA timestamp field census before source claim', 'Fresh production-clock seed eligibility and N1 native causal timing', 'Scaled actual B3 many-cause consumer cost', 'Historical-only/no fresh/different-record/crossboot/default/fullgates/merge/release/phase5+6'],
  'authorization': 'READONLY while9a9/current7 frozen; author only after Root terminal release and exact helper ownership lease. No native by author.',
}
out = Q/'HISTORICAL_SYSTEMCLOCK_N1_HELPER_PROPOSAL.json'
out.write_text(json.dumps(packet, indent=2, ensure_ascii=False)+'\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'original_helper_nodes': len(pins)}, indent=2))
