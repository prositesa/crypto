"""Read-only source review proofs; never imports project code or executes tests."""
import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
PACKET = Path(__file__).parent
ready = json.loads((PACKET / 'SOURCE_READY.json').read_text(encoding='utf-8'))
proof = {}
total = 0
for rel, pins in ready['pins'].items():
    candidate = (PACKET / 'files' / rel).read_bytes()
    assert hashlib.sha256(candidate).hexdigest() == pins['candidate_sha256']
    original_path = PACKET / 'originals' / rel
    original = original_path.read_bytes() if original_path.exists() else b''
    if original:
        assert hashlib.sha256(original).hexdigest() == pins['original_sha256']
        assert (ROOT / rel).read_bytes() == original
        committed = subprocess.check_output(['git', 'show', f'HEAD:{rel}'], cwd=ROOT)
        assert committed == original
    else:
        assert not (ROOT / rel).exists()
    if original:
        result = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--', str(original_path), str(PACKET / 'files' / rel)], capture_output=True, text=True, check=False)
        assert result.returncode == 1
        added, deleted = map(int, result.stdout.split('\t')[:2])
    else:
        added, deleted = len(candidate.decode('utf-8').splitlines()), 0
    assert (added, deleted) == (pins['added'], pins['deleted'])
    total += added + deleted
    proof[rel] = dict(candidate_sha256=pins['candidate_sha256'], added=added, deleted=deleted, current_CAS=True)

def functions(path):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}

old = functions(PACKET / 'v1-test194.py')
new = functions(PACKET / 'files/tests/unit/adapters/test_stream_delivery_lifetime.py')
old_tests = {name: body for name, body in old.items() if name.startswith('test_')}
assert len(old_tests) == 3
assert all(new[name] == body for name, body in old_tests.items())
assert total == 381
unchanged_source_nodes = {}
for filename, allowed in [('sbox_verbs.py', {'HubSubscription'}), ('user_stream.py', {'RelayedUserStream', '_Lifetime', '_Delivery', '_Accepted'})]:
    rel = 'src/trader/adapters/base/' + filename
    def named_nodes(path):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        return {node.name: ast.dump(node, include_attributes=False) for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
    original_nodes = named_nodes(PACKET / 'originals' / rel)
    candidate_nodes = named_nodes(PACKET / 'files' / rel)
    names = [name for name in original_nodes if name not in allowed]
    assert all(original_nodes[name] == candidate_nodes[name] for name in names)
    unchanged_source_nodes[filename] = names
report = {
    'reviewer': '/root/p6_parent_failure_cleanup independent of uid_peer author',
    'status': 'BOUNDED_STATIC_REVIEW_CLOSED_NATIVE_AND_FINAL_SIZE_HELD',
    'reviewed_main': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
    'source_ready_sha256': hashlib.sha256((PACKET / 'SOURCE_READY.json').read_bytes()).hexdigest(),
    'pins_CAS_and_size': proof,
    'original_three_tests_AST_exact': sorted(old_tests),
    'unchanged_source_class_function_AST': unchanged_source_nodes,
    'source_test_add_delete_total': total,
    'final_coordination_allowance': 19,
    'final_size_status': '381 verified; final actual source+test+all coordination must be <=400, otherwise SIZE_HELD. No hypothetical final fit certified.',
    'blocking_code_findings': [],
    'reasoning': [
        'HubSubscription advances revision synchronously before queueing every HubSignal/explicit GAP and implicit overflow GAP. Awaited observations see invalidation before async event consumer dequeues boundary.',
        'Each queue item carries its enqueue revision; get records that revision; _fresh tags each accepted event before buffering. Released lists retain original token instead of being relabeled by newer queue revision.',
        'delivery_current requires the exact held token identity, subscription lifetime/revision/epoch, and all stream/hub/subscription live flags. Newly manufactured equal tuples or arbitrary objects cannot become native delivery authority.',
        'Ordinary FRAME and wake leave revision unchanged; 64 queued ordinary frames preserve an observation. Actual subsequent delivery changes held token intentionally, so consumers must capture synchronously before await and validate before use.',
        'Overflow drains same old public item order, retains last signal and incoming object, and only adds internal tuple metadata. Existing wire decoding, UserEvent/EventStamp, order, dedupe identities, release/default/grant/timeout code is preserved.',
        'The three earlier test ASTs are independently exact. New parametrized function contributes six cases, total nine. GAP and buffered case use genuine async generator and hub link queue; disconnect/reconnect reach actual link drop/reopen; close flags actual; overflow exercises actual subscription put cap.',
        'No fake favourable lifecycle token, caller-created permission, exchange writes, account wallet proof, B2 factory proof or 6000 Clock proof introduced.'
    ],
    'risks_and_remaining': [
        'No tests executed by reviewer. Native new9 and affected Binance/Bybit/OKX stream regressions remain mandatory on exact adopted source and source identities.',
        'API is latest-delivery provenance, not account freshness or permission; downstream consumer must capture token with event before await, then check immediately before using awaited data.',
        'Ordinary progress guarantee applies below overflow and within unchanged lifecycle. Deliberate queue overflow correctly invalidates observations.',
        'Two close cases only assert immediate provenance invalidation; these tests do not prove pending async iteration wakes/terminates on subscription or hub close. Existing shutdown mechanics unchanged, outside this bounded new API review.',
        'New test on old source is missing-producer API, not a causal unsafe Bybit margin race; no baseline oracle shim accepted.',
        'No whole Phase5/6 acceptance. Genuine wallet/fresh same-account factory, 6000 Clock, gates/review/verified merge and final coordination remain separate unmet prerequisites.'
    ],
    'execution': 'AST/hash/diff-only read checks; no project import, pytest, Docker, SSH or native tests; cache files only.'
}
(PACKET / 'INDEPENDENT_REVIEW_PARENT_CLEANUP.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'status': report['status'], 'total': total, 'original_tests': len(old_tests), 'main': report['reviewed_main']}))
