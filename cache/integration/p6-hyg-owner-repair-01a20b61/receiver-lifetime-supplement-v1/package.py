"""Freeze a source/test-only supplement and its static, inverse and contract proofs."""
from pathlib import Path
from collections import Counter
import ast
import difflib
import hashlib
import json
import zipfile

area = Path(__file__).resolve().parent
v1 = area.parent / 'assembly-v1'
relative = 'tests/unit/service/test_native_paper_receiver_reads.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def write(name, value):
    target = area/name
    target.write_bytes((json.dumps(value, indent=2, sort_keys=True)+'\n').encode())
    return sha(target.read_bytes())
assert sha((v1/'MANIFEST.json').read_bytes()) == 'cb6c95aae99abfcba0e9d964627b41dbdd7f50fe0dea03377adaaeb783a39e11'
assert sha((v1/'SOURCE-GUARD.json').read_bytes()) == '4bf5aa8aee12fc0c5155d6b678aa635dbe4a70a239601d1cb512b2d430ba70f4'
before = (v1/'root/tree'/relative).read_bytes()
assert before == (v1/'p5/tree'/relative).read_bytes()
after = (area/'tree'/relative).read_bytes()
b, a = ast.parse(before), ast.parse(after)
new_names = {'_OwnedReceiverRead', '_hold_owned_receiver_read', 'test_genuine_receiver_owned_read_lifetime'}
def is_new(node):
    return isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in new_names
inverse = ast.Module(body=[n for n in a.body if not is_new(n) and not (isinstance(n, ast.ImportFrom) and n.module == 'threading')], type_ignores=[])
assert ast.dump(inverse, include_attributes=False) == ast.dump(b, include_attributes=False)
def segment(raw, node):
    start = min([node.lineno, *[x.lineno for x in getattr(node, 'decorator_list', [])]])
    return b''.join(raw.splitlines(keepends=True)[start-1:node.end_lineno])
originals = {}
for node in b.body:
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        current = next(n for n in a.body if type(n) is type(node) and getattr(n, 'name', None) == node.name)
        assert segment(before, node) == segment(after, current), node.name
        originals[node.name] = sha(segment(before, node))
old_asserts = Counter(ast.dump(n, include_attributes=False) for n in ast.walk(b) if isinstance(n, ast.Assert))
new_asserts = Counter(ast.dump(n, include_attributes=False) for n in ast.walk(a) if isinstance(n, ast.Assert))
assert not (old_asserts-new_asserts)
assert sum(old_asserts.values()) == 98
added = [n for n in a.body if is_new(n)]
assert {n.name for n in added} == new_names
for node in added:
    for item in ast.walk(node):
        if isinstance(item, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = item.targets if isinstance(item, ast.Assign) else [item.target]
            for target in targets:
                for child in ast.walk(target):
                    if isinstance(child, ast.Attribute) and isinstance(child.ctx, ast.Store):
                        assert isinstance(child.value, ast.Name) and child.value.id == 'self', ast.dump(child)
                    assert not (isinstance(child, ast.Subscript) and isinstance(child.ctx, ast.Store))
        if isinstance(item, ast.Call):
            assert not (isinstance(item.func, ast.Attribute) and item.func.attr in {'_PrimaryReadLoan', '_PrimaryLifecycle', '_PrimaryKey', 'setattr', 'setitem', 'model_construct'})
            assert not (isinstance(item.func, ast.Name) and item.func.id in {'setattr', 'object', 'eval', 'exec'})
test = next(n for n in added if n.name == 'test_genuine_receiver_owned_read_lifetime')
decorator = test.decorator_list[0]
assert isinstance(decorator, ast.Call)
variants = ast.literal_eval(decorator.args[1])
assert variants == ['observer-cancel', 'source-close', 'quiesce']
selectors = [relative+'::'+test.name+'['+case+']' for case in variants]
patch = ''.join(difflib.unified_diff(before.decode().splitlines(True), after.decode().splitlines(True), fromfile='a/'+relative, tofile='b/'+relative)).encode()
(area/'RECEIVER_LIFETIME_SUPPLEMENT.patch').write_bytes(patch)
# A literal inverse round-trip, without touching an index or source tree.
lines = patch.decode().splitlines(True)
reconstructed = []
cursor = 0
old_lines = before.decode().splitlines(True)
import re
for index, line in enumerate(lines):
    if line.startswith('@@'):
        match = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', line)
        assert match
        start = int(match.group(1))-1
        reconstructed.extend(old_lines[cursor:start]); cursor = start
    elif line.startswith(('---', '+++')):
        continue
    elif line.startswith(' '):
        assert old_lines[cursor] == line[1:]
        reconstructed.append(line[1:]); cursor += 1
    elif line.startswith('-'):
        assert old_lines[cursor] == line[1:]
        cursor += 1
    elif line.startswith('+'):
        reconstructed.append(line[1:])
reconstructed.extend(old_lines[cursor:])
assert ''.join(reconstructed).encode() == after
static = json.loads((area/'STATIC.json').read_text())
assert all(check['exit'] == 0 for value in static['contexts'].values() for check in value['checks'])
producer_pins = {}
frozen = json.loads((v1/'MANIFEST.json').read_text())
for label in ('root', 'p5'):
    producer_pins[label] = {}
    for path, entry in frozen['variants'][label]['exact8_paths'].items():
        raw = (v1/label/'tree'/path).read_bytes()
        assert sha(raw) == entry['after_sha256']
        producer_pins[label][path] = sha(raw)
source_guard = {
    'status': 'CACHE_TEST_ONLY_INVERSE_AND_STATIC_GREEN_RUNTIME_UNRUN',
    'v1_manifest_sha256': sha((v1/'MANIFEST.json').read_bytes()),
    'v1_source_guard_sha256': sha((v1/'SOURCE-GUARD.json').read_bytes()),
    'path': relative, 'before_sha256': sha(before), 'after_sha256': sha(after),
    'patch_sha256': sha(patch), 'patch_apply_roundtrip': True,
    'whole_module_AST_inverse': 'Exact v1 after removing only three appended definitions and ThreadEvent import',
    'original_top_level_definitions_raw_byte_held': originals,
    'original_assertions_held': 98, 'original_non_census_assertions_held': 85,
    'assertions_after': sum(new_asserts.values()), 'new_definition_count': 3,
    'no_product_state_attribute_or_subscript_writes': True,
    'no_loan_lifecycle_key_replica_constructors_or_monkeypatches': True,
    'producer_v1_pins_held': producer_pins,
    'selectors': selectors, 'runtime': 'UNRUN', 'tracked_source_writes': False,
}
guard_sha = write('SOURCE-GUARD.json', source_guard)
contracts = {
    'capture': 'Original PaperVenue.order_by_client_id PY_START supplies the genuine issued loan and actual key/task/lifecycle. Original PaperRepository.latest PY_START blocks its real Writer read with a bounded threading.Event after original read-budget ownership is installed.',
    'monitoring': 'Existing sys.monitoring facility; no product function replacement, custom VenueReads, injected loan, fake state or production hook. Monitor claims a free tool and restores all code-local events/tool ownership in finally after joining actual Tasks.',
    'observer_cancel': 'Open and verify share one real observer Task. Cancellation reaches the shielded observer; the actual owned Task, loan, captured map and resources remain live until the physical Writer is released.',
    'source_close': 'Call the original Source.close(). Observe its closed flag only, and retention of its actual bound lifecycle. After release the initiating read error must be PAPER_FINANCIAL_SOURCE_CLOSED, be the same object passed into original _query_scope_closed and remain the same _EconomicOutcome error; no ACTIVE_SCOPE_RETIREMENT note or map leak is accepted.',
    'quiesce': 'Start actual Source.quiesce_economic(); observe original _quiesce_primary_stage PY_START, then require quiescence pending while the owned Writer is held. Join physical retirement first and only then accept completed quiescence.',
    'actual_error_selection': 'Original primary_read_loan_writer_check rechecks Source close before key.revoked/life.revoked on every real Writer tick. Close therefore expects PAPER_FINANCIAL_SOURCE_CLOSED; the other two actual revocations expect PAPER_PRIMARY_READ_LOAN_CHANGED. Read-budget code preserves the original exception outside SQLite; query_order does not replace it.',
    'not_claimed': [
        'No runtime PASS or acceptance: all three controls remain Linux UNRUN.',
        'Healthy fixture finishes HELD with real remaining debt. No synthetic READY/S9 witness, completed debt or successful reopen is created.',
        'Pending original stage also has genuine task/loan/resource/state debt. The S9/reopen/protection-only refusal checks do not isolate read_queries from those other valid refusal causes.',
        'Producer close/quiesce failure under the real fixture remains a real failure, not a cleanup exception waiver or deadline retry.'
    ],
    'functional_wait': 'Every added blocking wait/join uses existing read_cases.FUNCTIONAL_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS/1000. Existing primary setup passes its unchanged real deadline to open/verify/reopen. No raw clock, production deadline replacement or busy spin is added.',
    'meaningful_proposed_Linux_mutations': [
        {'region': 'verify_primary_stage_key asyncio.shield(owned)', 'change': 'Remove observer shielding', 'expected': 'observer-cancel fails real owned-Task/map/resource retention before physical release'},
        {'region': '_query_scope_retire', 'change': 'Refetch _CHECK_SOURCE(scope.source) before captured-map retirement', 'expected': 'source-close retains original read error but causes ACTIVE_SCOPE_RETIREMENT note and map leak; assertions reject both'},
        {'region': '_quiesce_primary_stage', 'change': 'Remove actual pending-task join', 'expected': 'quiesce completes or faults before Writer release; assert not quiescence.done() rejects it'}
    ],
}
contract_sha = write('CONTRACT.json', contracts)
sync_sha = write('SYNC-STATUS.json', {'normal_sync_session': 52077, 'actual_result': 'LOCK_HELD', 'terminal_exit': 1, 'no_lock_override': True, 'source_writes': False, 'note': 'Earlier unresolved14259 is not claimed terminal. Supplemental CACHE construction needs no source lease; Root/P5 ownership unchanged.'})
controls_sha = write('LINUX-CONTROLS.json', {'runtime': 'UNRUN', 'selectors': selectors, 'initial_scope': 'Owner chooses official x86 DIAG/qualification after v1 adoption/review. No Windows product tests or runtime launched here.', 'expected_contract': contracts, 'no_healthy_READY_S9_reopen_credit': True})
manifest = {
    'status': 'CACHE_TEST_ONLY_SUPPLEMENT_STATIC_GREEN_LINUX_UNRUN_NOT_ADOPTED',
    'scope': 'One test file on frozen v1 candidate; no v1 bytes or product changed',
    'v1_manifest_path': str(v1/'MANIFEST.json'), 'v1_manifest_sha256': sha((v1/'MANIFEST.json').read_bytes()),
    'test_path': relative, 'before_sha256': sha(before), 'after_sha256': sha(after),
    'candidate': str(area/'tree'/relative), 'patch': str(area/'RECEIVER_LIFETIME_SUPPLEMENT.patch'),
    'patch_sha256': sha(patch), 'source_guard_sha256': guard_sha, 'contract_sha256': contract_sha,
    'static_sha256': sha((area/'STATIC.json').read_bytes()), 'linux_controls_sha256': controls_sha,
    'sync_status_sha256': sync_sha, 'selectors': selectors,
    'existing_assertions_raw_function_bytes': '98 v1 assertions including original85 non-census + overlap checks held; exact whole-module AST inverse and raw original definition byte checks GREEN',
    'static': 'AST1/Ruff1/format1 and normal strict Mypy8 with exact v1 shadows GREEN in Root and actualP5 contexts',
    'runtime': 'UNRUN', 'source_lease': 'NONE; CACHE only',
    'pending': ['P5 bounded v1 release and Root contextual adoption/review', 'Test-only adoption if owner accepts supplement', 'Official Linux runtime on actual qualified joined source; first actual failures remain failures'],
}
manifest_sha = write('MANIFEST.json', manifest)
with zipfile.ZipFile(area/'SUPPLEMENT.zip', 'w', compression=zipfile.ZIP_DEFLATED) as archive:
    for name in ('MANIFEST.json', 'SOURCE-GUARD.json', 'CONTRACT.json', 'STATIC.json', 'LINUX-CONTROLS.json', 'SYNC-STATUS.json', 'RECEIVER_LIFETIME_SUPPLEMENT.patch', 'root-ruff.txt', 'root-format.txt', 'root-mypy.txt', 'p5-ruff.txt', 'p5-format.txt', 'p5-mypy.txt'):
        archive.write(area/name, name)
    archive.write(area/'tree'/relative, relative)
with zipfile.ZipFile(area/'SUPPLEMENT.zip') as archive:
    assert archive.testzip() is None
    assert len(archive.namelist()) == 14
archive_sha = write('ARCHIVE.json', {'path': str(area/'SUPPLEMENT.zip'), 'sha256': sha((area/'SUPPLEMENT.zip').read_bytes()), 'members': 14, 'CRC': 'GREEN', 'manifest_sha256': manifest_sha})
print(json.dumps({'manifest_sha256': manifest_sha, 'guard_sha256': guard_sha, 'patch_sha256': sha(patch), 'after_sha256': sha(after), 'assertions_after': sum(new_asserts.values()), 'archive_sidecar_sha256': archive_sha, 'runtime': 'UNRUN'}))
