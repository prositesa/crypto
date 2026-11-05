"""Independent read/hash/AST review, without product import or test execution."""
import ast
from collections import Counter
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
parent = out.parent
ready_path = parent / 'C_READY_V2_HELD.json'
assert hashlib.sha256(ready_path.read_bytes()).hexdigest() == 'f0cb4a4744fa2efa1cc8a6bd6593593932f58a6f3f282f4921ebf034c802725e'
ready = json.loads(ready_path.read_text(encoding='utf-8'))
total = 0
for rel, pin in ready['pins'].items():
    data = (out / 'files' / rel).read_bytes()
    assert hashlib.sha256(data).hexdigest() == pin['candidate_sha256']
    previous = (parent / 'files' / rel).read_bytes()
    assert hashlib.sha256(previous).hexdigest() == pin['previous542_sha256']
    old = parent / 'originals' / rel
    if old.exists():
        assert hashlib.sha256(old.read_bytes()).hexdigest() == pin['original_sha256']
        result = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--', str(old), str(out / 'files' / rel)], capture_output=True, text=True, encoding='utf-8')
        assert result.returncode == 1
        a, d = map(int, result.stdout.split('\t')[:2])
    else:
        a, d = len(data.decode('utf-8').splitlines()), 0
    assert (a, d) == (pin['added'], pin['deleted'])
    total += a + d
assert total == 642
rel = 'tests/unit/store/test_reader_thread.py'
old_tree = ast.parse((parent / 'files' / rel).read_text(encoding='utf-8'))
new_tree = ast.parse((out / 'files' / rel).read_text(encoding='utf-8'))
def named(tree):
    return {node.name: node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
old, new = named(old_tree), named(new_tree)
policy = 'test_operation_or_submit_errors_release_real_resources_and_recover'
unchanged = [name for name in old if name != policy]
dump = lambda node: ast.dump(node, include_attributes=False)
assert all(dump(old[name]) == dump(new[name]) for name in unchanged)
old_asserts = Counter(dump(node) for node in ast.walk(old[policy]) if isinstance(node, ast.Assert))
new_asserts = Counter(dump(node) for node in ast.walk(new[policy]) if isinstance(node, ast.Assert))
assert not (old_asserts - new_asserts)
case_count = 0
for node in new_tree.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    count = 1
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
            assert ast.literal_eval(dec.args[0]) != 'request'
            count *= len(ast.literal_eval(dec.args[1]))
    case_count += count
assert case_count == 32
consumer = parent.parent / 'files/tests/unit/service/test_admin_read_isolation.py'
assert hashlib.sha256(consumer.read_bytes()).hexdigest() == '6b84764200a7e21fd08311481dc5e83037a3115dfafa45df0ea7f1a36ae5762a'
report = {
    'reviewer': '/root/p6_parent_failure_cleanup; independent of uid_peer C author',
    'disposition': 'C-SUBMIT-01 SOURCE_REMEDIED_PENDING_NATIVE; BOUNDED_SOURCE_REVIEW_CLOSED_0_NEW_BLOCKING_FINDINGS',
    'packet_sha256': hashlib.sha256(ready_path.read_bytes()).hexdigest(),
    'actual_source_location': 'natural-producer-C/v2/files; parent/files is preserved542, not V2',
    'all3pins_independently_exact': True,
    'source_plus_whole_test_git_count': total,
    'new_native_case_count': case_count,
    'unchanged_original_class_function_AST': unchanged,
    'immediate_submit_oracle_disposition': 'Only Rootf063 explicit policy function changed: failed submit cannot automatically retry sameReader; original remaining3fault behavior and ALL old Assert AST nodes retained. New FAILED policy adds healthyfinancialwriter+explicitnewOwner recovery. No hidden oracle weakening.',
    'old_policy_assert_AST_retained': True,
    'consumer265_unchanged': True,
    'new_blocking_source_findings': [],
    'critical_reasoning': [
        'Actual local CPython314 Lib/concurrent/futures/thread.py confirms queue.put occurs BEFORE _adjust_thread_count/Thread.start and returnedFuture. submitfailure therefore may leave enqueued work. V2 holds reader _state across submit: any real newly started worker blocks before its identity/StoreIO until exception path has cancelled its exact Event, latched FAILED and released only its active admission.',
        'Same executor shutdown(wait=False,cancel_futures=True) drains queued Future items without joining while _state held. No new pools, orphan lists or retries. Cleanupfailure remains cause of original submit_error; even if drain fails, FAILED prevents all new admission and later safe close drains sameexecutor. Root deliberately chose FAILED-until-explicitOwner-reopen policy.',
        'Worker checks exact active Event + FAILED/cancel before recording actual Thread object or entering Store. Finally changes state/admission only when its Event is still current; it clears Thread only when exact current_thread matches. Thus stale dequeued item cannot release a later admission or invoke callback. One executor maxworker and oneadmission enforce that legitimate event owner is unique.',
        'ISO01 captured same_owner keeps nativeClock/Store/WriterConnection/DatabaseFile identity and live flags, Settings/SchemaFact exact types+values. Generic equality/unhashable Clock cannot substitute identity. Deadline from capturedClock positive actualcallerbudget; ISO02 last begins at admittedsample and finalcallback reuses SAME monotonic/check closure after worker Storeclose.',
        'Selfjoin guard uses actual Thread objects; Writer rejects reader or ownwriter selfclose before closedflags or Storechanges. close joins outside reader state. Original writer call/run/_work/schema_fact/_close behavior unchanged, financial submitqueue never diverted to reader.',
        'Real new fault fixture identifies OWNED executor by CPython worker Thread args weakref, proves workqueue already nonempty and delegates unrelated Thread.start. It refuses start before real native Thread.start rather than fabricating SQL/read results. Tests verify originalRuntimeError/OSErrorcause, stable queue across repeatedrefusal, sameexecutor identity, actualDbJournal500commit, FD/thread retirement and freshOwner reading durable dispatch.',
        'File rename/schema tests gate reader before Storeopen and restore path/schema in finally; generation tests restore monkeypatch before owner teardown. NativeThread fault patch scopes undo before owner.close so cleanup can use realshutdown. No fork, account/API/LIVE/paid or unrelated threadkill.'
    ],
    'remaining_qualification_and_risks': [
        '642 BEFORE coordination is necessarily SIZE_HELD; sourceclosed0 is not adoption/merge/wholephase acceptance. No fitrefactor authorized or implied.',
        'A683558 is a static dependency shadow, not accepted merged API. Actual A critical/native/gates/verifiedmerge must precede C; B is not C dependency.',
        'New native cases and all old32 exact source scope UNRUN. Baseline new afterenqueue tests on preserved542 require Root-qualified outer drain/reap; a source counterexample is not nativeRED or unsafefinancialacceptance.',
        'Some original tests release gates in finally but await task after finally; if a body assertion fails, asyncio.run cancels pending work and ownerfixture.close ultimately joins. An explicit async task+gate fixture could make error-path reaping clearer without changing cases/assertions, but must preserve exact mutation lifetime/file restoration/closingtask semantics. This is a clarity recommendation, not a claimed leak/source blocker or fit400 solution.',
        'NativeThread.start control directly qualifies actual refusal BEFORE thread starts; it does not prove arbitrary custom executor behavior that starts a thread then violates start contract by raising. Exactentry guards still fence stale StoreIO; no broad atomic threadcreation claim.',
        'Cooperative Clock/query boundaries do not preempt kernelIO/SQLitebusywait/hugecallback/GIL; syncclose can block service eventloop. FAILED reader requires maintenance/quiescence+actualOwner recompose, not transparent retry. D must qualify actual service error normalization/rebind separately.',
        'Path-before/after checks do not provide atomicfd replace-and-restore isolation; privatefield instantaneous mutation cannot be fenced as OS authority. No newly positive account/authorization/default truth.',
        'Literal ROOT plans/API/source/currentarchitecture/fullgate qualification remains pending; host static reports are not a native/runtime proof.'
    ],
    'source_checked_without_execution': ['C V2 ReaderThread/WriterThread/whole447test', 'preserved542 originals and policy test diff', 'local CPython314 ThreadPoolExecutor.submit/_adjust_thread_count/shutdown', 'A683 contract/pin relation; B absence'],
    'execution': 'Read-only source/hash/AST/gitnumstat; saved this independentcache report/helper only. No project imports, pytest, Docker, router, source/test edits or tracked state changes.'
}
(out / 'INDEPENDENT_CRITICAL_REVIEW_PARENT_CLEANUP.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'disposition': report['disposition'], 'size': total, 'newcases': case_count, 'sha256': hashlib.sha256((out / 'INDEPENDENT_CRITICAL_REVIEW_PARENT_CLEANUP.json').read_bytes()).hexdigest()}))
