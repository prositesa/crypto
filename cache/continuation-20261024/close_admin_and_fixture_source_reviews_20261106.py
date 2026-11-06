from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
ADMIN = ROOT / '.cache/p6-full-closure/p5-admin-audit-snapshot-20261106'
FIX = ROOT / '.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/fixture-correction-v2-read-bounds'
BASE = 'abe19cb0cd687f3fc0b093472f36ca0e2e6d6bc2'
HEAD = '604802c97821a2a6ff68544d94625d6a70545c86'
PEER = 'c942a6bbcdee5e11a83fc4a178d4e5a74a1b0981'

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

def blob(head, path):
    return git('show', head + ':' + path)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(path, value):
    encoded = json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    if path.exists():
        assert path.read_text(encoding='utf-8') == encoded, path
        return
    path.write_text(encoded, encoding='utf-8')

def functions(tree):
    result = {}
    def visit(node, scope):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = (*scope, node.name)
            if not isinstance(node, ast.ClassDef):
                assert scope not in result
                result[scope] = node
        for child in ast.iter_child_nodes(node):
            visit(child, scope)
    visit(tree, ())
    return result

production = ['src/trader/store/' + x + '.py' for x in ('audit_db', 'connection', 'reader_thread', 'writer_thread')]
tests = ['tests/unit/store/test_audit_abort.py', 'tests/unit/store/test_reader_thread.py', 'tests/unit/service/test_admin_reads.py', 'tests/unit/service/test_admin_read_isolation.py']
assert set(git('diff', '--name-only', BASE, HEAD).decode('utf-8').splitlines()) == set(production + tests + ['docs/HANDOFF.md'])
assert sha((ADMIN / 'FULL_BASE_TO_604802C97.patch').read_bytes()) == 'b852c8a740a0b8ce4233909c21704052d374b2d36354f70c037dd1a0a240a336'
terminal = json.loads((ADMIN / 'NESTED_AND_AFFECTED113_TERMINAL.json').read_text(encoding='utf-8'))
assert terminal['head'] == HEAD and terminal['counts'] == {'passed': 113}
assert terminal['tracked_and_archive_after_held'] and terminal['owned_CID_absent'] and terminal['deselected'] == 0 and not terminal['skips']
asserts = 0
for path in tests:
    before, after = [ast.parse(blob(head, path).decode('utf-8')) for head in (BASE, HEAD)]
    old, new = functions(before), functions(after)
    for name, node in old.items():
        a = [ast.dump(x, include_attributes=False) for x in ast.walk(node) if isinstance(x, ast.Assert)]
        b = [ast.dump(x, include_attributes=False) for x in ast.walk(new[name]) if isinstance(x, ast.Assert)]
        assert a == b, (path, name)
    asserts += sum(isinstance(x, ast.Assert) for x in ast.walk(before))
review = {
    'status': 'CLOSED_NO_BLOCKING_SOURCE_FINDINGS',
    'reviewer': 'Root01a187fc, independent of UID author',
    'base': BASE, 'source': HEAD,
    'scope': 'One integrated own-goal review of four complete production modules and four complete changed test modules, including nested work-depth correction; inherited train6 has separate qualification.',
    'exact_input_sha256': {p: sha(blob(HEAD, p)) for p in production + tests},
    'old_assertions_preserved': asserts,
    'reviewed': [
        'Original per-row verifier and abort checks preserved in extracted checked_row; reader rehashes full anchor body plus tail.',
        'Actual writer and Store/read-handle custody; offer before BEGIN; first actual WAL read before fixed fresh writer observation.',
        'Same-connection data_version and accepted authorizer schema epoch, original decisions unchanged; external changes invalidate optimization and fall back to original verifier.',
        'Authored candidate published only after outermost native work exits in autocommit; rolled-back candidate never published.',
        'Confirmed prior nested same-writer transaction finding repaired by owner-thread depth; real SystemClock 20k nested service control passes.',
        'Financial admission and metadata coalescing ordered by same lock; busy financial writer falls back without queueing metadata; older running observation cannot attest a later snapshot.',
        'Cancellation retains at most one metadata future; original 500ms reader budget, snapshot rollback, file/schema checks and physical retirement remain.',
        'Adversarial external drop/restore/schema-cookie reset, rollback, foreign file, old snapshot, schema permissions, held writer, old-running/coalesced cancellation, and real service history controls reviewed.'
    ],
    'evidence': {'original_causal': 'ORIGINAL_CAUSAL_TERMINAL.json: actual service20k UNAVAILABLE, no inferred hidden inner exception', 'be0_new10': '10PASS retained, not replayed', 'current_affected': terminal},
    'unaccepted': ['ARM current-source checks', 'current-input architecture and whole gates', 'Claude train6 integration', 'unrelated PR108 socketTimeout debt', 'verified main merge', 'phase5/6 acceptance and deployment'],
    'merge_ack': False,
    'checker_preflight': 'Original helper-name collision stopped before review receipt/HANDOFF; script and failure preserved. Corrected checker uses lexical qualified names, no source/test edits or test replay.',
}
save(ADMIN / 'INDEPENDENT_INTEGRATED_SOURCE_REVIEW_ROOT_6048.json', review)

ready_path = FIX / 'SOURCE_READY.json'
assert sha(ready_path.read_bytes()) == 'd12d49be5b9a848cfcd10199d3e44bb8a02f36ea1a7284e1ac70b8011be75078'
ready = json.loads(ready_path.read_text(encoding='utf-8'))
assert ready['source_head'] == PEER and ready['old_asserts'] == 610
assert not git('diff', '--name-only', '2b4735be835ab089fdf76d779a091f199842a6ea', PEER, '--', 'src', 'deploy').strip()
assert sha(blob(PEER, 'tests/unit/adapters/test_gate_face_send_window.py')) == '579fb38f09533db17274f8f9ae87e6c7610a0407daf7daf75f05103014ff6bf2'
driver = Path(ready['driver'])
assert sha(driver.read_bytes()) == ready['driver_sha256']
old_driver = FIX.parent / 'fixture-correction-v1/native-peer-driver-v4-functional/run_peer_checked.py'
rebuilt = old_driver.read_text(encoding='utf-8')
for old, new in ready['driver_rebinds'].items():
    assert old in rebuilt, old
    rebuilt = rebuilt.replace(old, new)
assert ast.dump(ast.parse(rebuilt), include_attributes=False) == ast.dump(ast.parse(driver.read_text(encoding='utf-8')), include_attributes=False)
machine = ast.parse(blob(PEER, 'tests/unit/store/test_order_machine.py').decode('utf-8'))
readers = [x for x in ast.walk(machine) if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == 'OrderMachineRepository']
assert len(readers) == 4  # Three inherited inputs plus the unchanged explicit500 retirement probe.
assert all(any(k.arg == 'timeout_ms' and isinstance(k.value, ast.Constant) and k.value.value == 500 for k in x.keywords) for x in readers)
fixture_review = {
    'status': 'CLOSED_NO_BLOCKING_FIXTURE_OR_DRIVER_DELTA_FINDINGS',
    'reviewer': 'Root01a187fc, independent of P6 author', 'source': PEER,
    'review': 'Functional writer helper wiring, true late500 subject, three explicitly pinned machine read500 consumers, actual service-factory fixture label, all610 assertion ASTs and peer whole-file identity preserved. Claude four App calls remain separately leased. Root dynamic read-input finding repaired, not merely AST-unchanged.',
    'driver': str(driver), 'driver_sha256': ready['driver_sha256'],
    'driver_inverse_AST_exact_after_only_six_binding_replacements': True,
    'inner_sha256': ready['inner_sha256'],
    'production_unchanged_from_prior_reviewed_E2': True,
    'disposition': 'First five native peer cases may run on exact frozen c942 source through reviewed fixed driver. Earlier queues were UNRUN. Scope remains actual UID1010 peer DATA, not genuine SafeBox Guard/Core1001/Clock/default factory or full gate acceptance.',
    'native': 'UNRUN at review', 'merge_ack': False,
    'checker_preflight': 'Original expected-three-call static check stopped after source receipt but before fixture receipt/HANDOFF. Whole module has four calls, including unchanged explicit500 retirement probe. All four now checked; script/failure retained. No test outcome or native execution inferred.',
}
save(FIX / 'INDEPENDENT_FIXTURE_DRIVER_REVIEW_ROOT.json', fixture_review)

helper = runpy.run_path(str(ROOT / '.cache/continuation-20261024/record_terminal_20261105.py'), run_name='helper')
main = git('rev-parse', 'HEAD').decode('utf-8').strip()
new_main = helper['update'](ROOT, main, 'docs: close bounded source reviews and release first native controls', [
    ('- **P5 actual admin read isolation INTEGRATED CURRENT', '- **P5 actual admin read isolation INTEGRATED CURRENT (Root01a187fc / UID author / win-naji; PR141 DRAFT):** Source604802c97 now passes the current113 affected cases, including the real SystemClock20k nested same-writer service scenario, raw a3e9b429. Its complete2165 source/archive/image and owned-container retirement held. Earlier be0 new10 PASS remains retained and was not repeated. Root completed one integrated independent source review of all four production modules and four whole changed tests, including the repaired nested-work finding, with no remaining blocking source findings. Product500ms, full anchor-body and tail verification, original authorizer decisions and old assertions remain fixed. Evidence: p5-admin-audit-snapshot-20261106/INDEPENDENT_INTEGRATED_SOURCE_REVIEW_ROOT_6048.json. Original20k causal FAIL dcf0dbf5 remains preserved. PR141 inherits unmerged train6; Claude may integrate this exact bounded goal for current-source qualification, not merge automatically. ARM, affected architecture, whole gate, independent socketTimeout debt, verified merge, deployment and full phase acceptance remain open. UID now independently reviews PR142 source; it does not duplicate its own completed native checks.'),
    ('| P5 actual admin read isolation |', '| P5 actual admin read isolation | Root01a187fc / UID author / win-naji; PR108 + PR141 DRAFT | Current6048 affected113 PASS; retained be0 new10 PASS; integrated Root source review CLOSED with no blockers. Exact train6 integration/current gates/ARM/merge remain open, no MERGE ACK. |'),
    ('- **P5 native E2 persisted order machine CURRENT', '- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 successor / win-naji; PR134 DRAFT):** Same-PR source c942a6bbc corrects functional writer waits using the unified30000 helper while preserving true deterministic late500 and all three actual OrderMachineRepository read500 consumers. Root found the dynamic read inheritance despite unchanged original call AST; all three inputs are now explicit500. The actual App change is the E2 service-factory positive fixture, not HYG2; Claude retains its four separate App changes. All610 assertions, peer whole file579fb38f and production658 are preserved. Independent fixture and six-pin driver delta review is CLOSED with no blockers: fixture-correction-v2-read-bounds/INDEPENDENT_FIXTURE_DRIVER_REVIEW_ROOT.json. Full2149 Git/source/ZIP b413314c and driver342b2ade are ready for the FIRST native5 peer cases; old waiting queues remain UNRUN, not test outcomes. Prior E8 eight passes and HYG2 six passes are reused. Production Clock/PlanInputs/SYSTEMALGO/registry/default factory, full acceptance gates, verified main merge and deployment remain open.'),
    ('| P5 native E2 persisted order machine |', '| P5 native E2 persisted order machine | Root01a187fc / P6 successor / win-naji; PR134 DRAFT | c942 functional fixture correction source reviewed; machine read500 explicit, product/asserts exact. Fixed peer driver released for FIRST native5 on exact freeze; factory and full acceptance open. |'),
    ('- **P6 native ARM installed role control CURRENT', '- **P6 native ARM installed role control CURRENT (Root01a187fc / P6 successor target coordinator / win-naji; PR140 DRAFT):** Source031 changed eleven x86 cases PASS dcb4181d and old composed causal four FAIL b353ca33 remain preserved; prior130 not repeated. Current adbd Windows host admission, source reviews, actual detached verification context, packet69aa28db and fixed one-shot caller review are ready. P6 resumes target coordination now its PR134 fixture source is frozen; Root retains main acceptance/release ownership. Read-only original .3 lock check still found Claude train5-arm actual owner4633/pgid4630; receipt TARGET_READONLY_BUSY_TRAIN5_CURRENT.json records no lock write, sweep or invocation. Reserved next turn remains ordinary current19, then ONLY after qualified pass and actual lock release the existing fixed installed-role purpose. No BUSY retry loop or force. Full IMAGE/import/init/pins/slot/startup/whole gates/verified merge/deployment and Phase6 acceptance remain open.'),
    ('| P6 native ARM installed role control |', '| P6 native ARM installed role control | Root01a187fc / P6 successor target coordinator / win-naji; PR140 DRAFT | Exact adbd19 ready, original .3 lock still held by Claude train5; next reserved turn. Fixed installed purpose conditionally released only after19 strictPASS and cleanup. Full acceptance open. |'),
], '- ROOT نجح إصلاح قراءات الإدارة في ١١٣ حالة وأُغلقت مراجعته البرمجية. تصحيح مهلات اختبارات الأوامر اجتاز المراجعة، وفحوص الراوتر تنتظر انتهاء دور كلاودي. القبول الكامل للمرحلتين ما زال مفتوحًا.', cleanup_root_summaries=True)
save(ADMIN / 'ROOT_6048_REVIEW_RECORD.json', {'main': new_main, 'source_review': str(ADMIN / 'INDEPENDENT_INTEGRATED_SOURCE_REVIEW_ROOT_6048.json'), 'fixture_review': str(FIX / 'INDEPENDENT_FIXTURE_DRIVER_REVIEW_ROOT.json')})
print(json.dumps({'main': new_main, 'admin_source_review': review['status'], 'fixture_driver_review': fixture_review['status']}, indent=2))
