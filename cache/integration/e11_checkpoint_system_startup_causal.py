import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1'
CLAIM = 'd3c2431a2a4413e8019d68956cdcaeddc3e0c67f'
TEST = 'tests/unit/service/test_system_startup_recovery.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert git('rev-parse', 'HEAD').decode().strip() == CLAIM
assert not git('diff', '--name-only')
assert git('status', '--porcelain').decode().splitlines() == ['?? ' + TEST]
proof = Q / 'ORIGINAL_CAUSAL_SOURCE_PROOF.json'
assert not proof.exists()
source = (W / TEST).read_text(encoding='utf-8')
tree = ast.parse(source)
tests = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
assert tests == ['test_original_system_resume_keeps_core_loop_live_while_full_writer_is_held']
assert not any(isinstance(n, ast.Name) and n.id == 'ManualClock' for n in ast.walk(tree))
assert 'Timer(2.0, emergency_release)' in source
assert '_HISTORY_ROWS = 20_000' in source
assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize' for n in ast.walk(tree))
assert not git('diff', '--name-only', 'b9cfb0daf71cbaf79aa003b784ef7d8c08eef429', '--', 'src', 'tests', 'pyproject.toml', '.importlinter')
inputs = ('src/trader/execution/engine.py', 'src/trader/sys/service/oms_runtime.py', 'src/trader/sys/service/order_records.py', 'src/trader/sys/service/runtime_inputs.py', 'src/trader/store/journal_db.py', 'src/trader/store/runtime.py', 'src/trader/sys/service/retained_job.py', 'tests/support/journal_wait.py', 'tests/unit/execution/test_crash_points.py', 'tests/unit/recon/test_recovery.py')
pins = {p: sha((W / p).read_bytes()) for p in inputs}
assert pins['src/trader/execution/engine.py'] == '6b90850584fc21d1706285a870888117f8ae4d54c78831363b221be248f11d1e'
assert pins['src/trader/sys/service/oms_runtime.py'] == 'd37b3dd3c26f6806b394304370ca593624c8843d05e92c1d516d3e1bbc9bf329'
record = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'state': 'TEST_ONLY_ORIGINAL_SOURCE_CAUSAL_CONTROL_PREPARED_STATICS_GREEN_NATIVE_UNRUN',
    'claim': CLAIM,
    'test_sha256': sha((W / TEST).read_bytes()),
    'selector': TEST + '::' + tests[0],
    'input_sha256': pins,
    'product_oldtests_and_input_graph': 'ALL existing src/tests/config/package/import inputs byte exact frozenqueryb9; only new test and ownHANDOFF. No product methods moved/split/renamed or native authority/cache/factory introduced.',
    'fixture': 'Actual SystemClock/runtime Writer/financial/native Risk and original ExecutionFactory off-loop constructor; actual two distinct scoped ExecEngines share original NativeOrderRecords/machine/intake and exact original DbJournal as SystemLedger before real bind/seal; no direct user insertion or postbinding actor mutation. Entry/clock/market/registry business DATA grants no LIVE/peer/source authority.',
    'history': '20000 real SystemWrite cancellation requests use exact six-field CancelRequest, original operation/envelope/system_record/WRITE_TABLE/native builder/hash/boot. Original reserve_pending+close_pending create audited historical NOT_SENT dispatches in one actual FULL. Actual ownSENT/foreignCREATED+SENT retained; unheld positive scan is original algorithm; fresh ownCREATED reserved only after baseline.',
    'causal': 'Actual same Writer held under original FULL/publication boundary; external2s subject-only release watchdog, real1ms tick, actual ORIGINAL Engine.resume_system Task. First assertion after realtick targets Core SYSTEM recovery waited on held Writer before an outer wait may mask it. No fix or fail-before/pass-after claim: actual native result UNRUN.',
    'cleanup': 'Unconditional Writer release/Timer cancel+join; pulse finally always awaits original recovery Task; outer finally awaits actual Writer-call future; original AsyncOmsRuntime.reap joins owned startup/claims/read/ack/financial pools before borrowed Store closes. Correct native report/state/foreign/financial assertions remain unchanged.',
    'statics': {'actual_tool_chunk': '31241b', 'ruff': 'GREEN', 'format': 'GREEN', 'mypy_strict': 'GREEN1', 'initial_refusals': 'INITIAL_STATIC_PREPARATION_REFUSALS.json preserved exact tool e1e63b/9dc4d0; import sort/keyword bool and same concrete-journal identity typing only corrected; no native was launched.', 'import32': 'Reuse actualtask444 import32 source proof only after ALL src/config/package/import inputs byteexactb9; new test is outside product grimp graph. Current defaultpregate remains next, no source result upgraded.'},
    'native': 'UNRUN / Docker-router0 under ClaudeTRAIN7 exclusive',
    'next': 'Clean test-only WIP commit and default current-main pregate; Root nonauthor source/caller preparation review then coordinated ORIGINAL diagnostic only after native release. No product change until actual causal measurement and explicit file lease. Printed all-owner affected/native/whole/train/main/router/phase5-6 acceptance OPEN.'
}
proof.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
proposal = {
    'status': 'LATER_PRODUCT_PROPOSAL_ONLY_AFTER_ACTUAL_ORIGINAL_CAUSE_AND_LEASE',
    'supersedes': 'Earlier preflight8c suggested adding recovery methods directly to legacy AsyncSettlement. Root latest instruction preserves legacy protocol/users: that alternative is withdrawn; prior packet retained historical design evidence.',
    'engine': 'Keep legacy AsyncSettlement Protocol/methods unchanged. Add separate explicit native SYSTEM recovery port, optionalNone default; bind only through actual native composition (e.g. keyword-only system_recovery option on original bind_async_settlement, preserving all legacy calls). Original _resume_system captures explicit port once then only replaces its four blocking primitive calls with awaits when port is bound. Original legacy no-port reducer path, checks/order/locks/scopes/report constructors stay unchanged. No copied reducer or worker event loop.',
    'actual_receiver': 'Actual concrete AsyncOmsRuntime binds itself explicitly for its genuine native actor, captures new port+same _system/native_journal in original ports. A legacy injected settlement is never classified native by presence/shape. At actual system entry use metadata-only captured-port/owner identity check without adding financial-busy/report gate to risk reduction; this prevents a replaced fake port returning an empty list before real receiver checks execute. Receiver primitives require actual sealed actor +_users[currentTask][2], same journal/SystemLedger/native records/Clock/financial; existing singleton fallback grants no recovery proof.',
    'worker': 'Reuse existing _reads pool and retained typed recovery call/result arm, fixed captured original DbJournal.load_keys/record/dispatch_state/never_sent only; native._check remains worker-only. Capture actor/Task/journal/key/scope/current input once before queue; retain until physical collection/reap/error. Original NativeOrderRecords.owns_recovery remains on Core Task. No new Reader/pool/cache authority, guessed timeout/TTL/retry or deadline renewal.',
    'startup': 'Root runtime_inputs lease captures all sealed actual actors/fullscope coverage and exact same native ledger before first Source.start/VenueStart/write. _starting Task awaits every original resume_system and publishes private per-actor completion entry only AFTER actual return; authentic returned() validzero, globally shared emptytuple identity alone insufficient. Source consumes actual owner/_starting/runtime/actor/scope/entry lineage under successor ABI agreement; Source missing/failure remains held.',
    'future_source_lease': ['src/trader/execution/engine.py: separate native port ABI/binding and original _resume_system I/O only', 'src/trader/sys/service/oms_runtime.py: original native binding/captured-port metadata and typed retained primitive arm/cleanup', 'src/trader/sys/service/runtime_inputs.py: Root startup/per-actor completion retention only', 'src/trader/sys/service/recon_runtime.py: successor-owned actual report-lineage consumer ABI only after release'],
    'gate_debt': 'No source edit authorized before original native cause. No method move/split baseline waiver. Actual eight original Engine H5 anchors count1 retained bounded; historical1325 is not current fullH5. Root judges actual affected H1-H5/original recovery/native/current inputs and default printed all-owner scope before full/merge acceptance.'
}
(Q / 'LATER_EXPLICIT_NATIVE_PORT_DELTA_PROPOSAL.json').write_text(json.dumps(proposal, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover / Root coordinator / win-naji; TEST-ONLY ORIGINAL SYSTEM recovery causal control AUTHORED, nativeUNRUN/NOTREADY. Lease only NEW whole test_system_startup_recovery.py +HF on codex/p5-system-startup-recovery/baseb9; Engine6b9085/OMSd37/nativeRecords/journal/runtime_inputs/oldtests ALLbyteexact original. RealSystemClock/original retainedfactory/TWOactualregistered scope actors/SystemLedger nativejournal BEFOREbind/seal; no fakeTask/_users injection. Actual originalbuilder20000 historicNOT_SENT dispatches+ownSENT/foreignCREATED+SENT/unheldvalidscan/freshownCREATED thenactualFULL-heldWriter2s subjectwatchdog/real1ms heartbeat. All original budget/state/report/foreign/financial/physicalretirement assertions retained. Ruff/format/strictmypy1GREEN31241b; initialstaticrefusals preserved, no native/importtest. Source proof Q/system-startup-recovery-v1/ORIGINAL_CAUSAL_SOURCE_PROOF.json; laterexplicitnativeport proposal preserveslegacyprotocol/users, NO productfix yet. Next cleanWIP/defaultcurrentmainpregate/Rootnonauthorpreparationreview, coordinated originaldiagnostic AFTERexclusiveTRAIN7release. No methodmove/split baseline waiver; allnative/allowner/whole/train/merge/phase5-6 OPEN.')
for prefix in ('- **P5 SYSTEM startup recovery CURRENT:**', '| P5 SYSTEM startup recovery |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / win-naji | ' + state + ' |'
prefix = '- P5 SYSTEM startup recovery:'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = prefix + ' اختبار السبب اتكتب بالساعة الحقيقية ودفتر٢٠ألف أمر ومنفذين فعليين لنطاقين؛ فحوص التنسيق والأنواع ناجحة. المحرك الأصلي لم يتغير والاختبار الفعلي لم يُشغّل؛ التالي فحص التجهيز ثم قياس السبب بعد تحرير تشغيل كلاودي.'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for argv in (['git', 'diff', '--check'], ['git', 'add', '--', TEST, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'test: prepare original native SYSTEM recovery held-writer causal control'], ['git', 'push', 'origin', 'codex/p5-system-startup-recovery']):
    subprocess.run(argv, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
assert git('diff', '--name-only', CLAIM, head).decode().splitlines() == ['docs/HANDOFF.md', TEST]
(Q / 'ORIGINAL_CAUSAL_SOURCE_COMMIT.json').write_text(json.dumps({'head': head, 'test_sha256': record['test_sha256'], 'proof_sha256': sha(proof.read_bytes()), 'native': 'UNRUN', 'source_fix': False}, indent=2) + '\n', encoding='utf-8')
print('SOURCE_WIP', head)
print('PROOF', sha(proof.read_bytes()))
print('TEST', record['test_sha256'])
