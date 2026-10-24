"""Freeze authorized source and a native selection proposal; no project imports or pytest."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
BASE = Path(__file__).resolve().parent
preimage = json.loads((BASE / 'preimage.json').read_text())
files = preimage['new_paths_absent']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


for path, digest in preimage['preserved'].items():
    assert sha(WT / path) == digest, path
static = json.loads((BASE / 'static-r3/receipt.json').read_text())
assert static['status'] == 'STATIC_PASS'
pins = {path: sha(WT / path) for path in files}
assert pins == static['source_files']
case_counts = {}
clock_calls = []
io_calls = []
for path in files:
    tree = ast.parse((WT / path).read_text())
    names = {node.target.id: node.value for node in tree.body
             if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            label = ast.unparse(node.func)
            if label in {'time.time', 'time.monotonic', 'time.perf_counter', 'datetime.now', 'datetime.utcnow'}:
                clock_calls.append({'path': path, 'line': node.lineno, 'call': label})
            if path.endswith('server.py') and path.startswith('src/') and label in {
                'asyncio.timeout', 'asyncio.start_unix_server', 'peer.getsockopt',
                'listener.getsockopt', 'writer.get_extra_info', 'reader.readexactly',
                'reader.read', 'writer.write', 'writer.drain', 'writer.close', 'writer.wait_closed',
            }:
                io_calls.append({'path': path, 'line': node.lineno, 'call': label})
    if path.startswith('tests/'):
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
                continue
            count = 1
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                    values = decorator.args[1]
                    if isinstance(values, ast.Name):
                        values = names[values.id]
                    assert isinstance(values, (ast.List, ast.Tuple)), ast.dump(values)
                    count *= len(values.elts)
            case_counts[path + '::' + node.name] = count
assert not clock_calls
frozen = BASE / 'frozen'
assert not frozen.exists()
for path in files:
    target = frozen / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((WT / path).read_bytes())
    assert sha(target) == pins[path]
selection = {
    'status': 'FROZEN_NATIVE_PROPOSAL_ONLY_NO_EXECUTION',
    'selectors': ['tests/safebox/attestd/test_slots.py', 'tests/safebox/attestd/test_server.py'],
    'expected_new_cases_static': sum(case_counts.values()), 'case_counts': case_counts,
    'source_pins': pins,
    'actual_kernel_evidence': 'Native Linux uid1000 is observed with SO_PEERCRED and refused by actual AttestServer.start listener. It is not a permitted brn positive.',
    'real_timeout_evidence': 'Real partial AF_UNIX clients, prefix/body/slow-split; one timeout surrounds the entire frame, never reset per read.',
    'synthetic_positive_scope': 'Internal admitted-profile coroutine with synthetic tree pins/backend/ack only; no actual vendor/IMAGE/charter/attestation authority.',
    'affected_shared_controls_root_must_append_after_coherent_metadata': [
        'tests/safebox/frozen/test_boundary.py exact affected FILE inventory controls',
        'tests/architecture/test_tripwires.py exact scope/clock/encoding/package/grant controls',
    ],
    'no_replays': 'No old149/8/70/145/97/2327 suite replay; root checkpoints and chooses precise affected controls.',
}
(BASE / 'native-selection.json').write_text(json.dumps(selection, indent=2, sort_keys=True) + '\n', encoding='utf-8')
rows = [{'path': path, 'sha256': digest} for path, digest in pins.items()]
(BASE / 'manifest-rows-for-root.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')
receipt = {
    'status': 'FROZEN_SOURCE4_STATIC_PASS_NATIVE_AND_PEER_PENDING',
    'release': {k: v for k, v in preimage.items() if k != 'preserved'},
    'owned_paths': pins, 'preserved_dependency_pins': preimage['preserved'],
    'static': {'path': str(BASE / 'static-r3/receipt.json'), 'sha256': sha(BASE / 'static-r3/receipt.json')},
    'native_selection': {'path': str(BASE / 'native-selection.json'), 'sha256': sha(BASE / 'native-selection.json'),
                         'expected_new_cases_static': sum(case_counts.values())},
    'manifest_rows': {'path': str(BASE / 'manifest-rows-for-root.json'), 'sha256': sha(BASE / 'manifest-rows-for-root.json')},
    'mechanics': [
        'Actual AF_UNIX/SO_PEERCRED binding, never a request UID/provider override.',
        'Fixed existing CallRun512KiB bound; explicit finite trusted timeout for a whole header+body operation.',
        'Mandatory explicitly shared SlotPool; atomic pinned3host/1provider, no queue/retry; identity receipts and captured provider counters prevent foreign/duplicate/tampered returns.',
        'Missing execution/attestation/timeout or unknown release pins refuses; only exact acknowledged typed/bound frame bytes can leave.',
        'Per-call lease released on every completion/refusal/cancellation/disconnect; trusted backend cancellation contract remains explicit.',
    ],
    'clock_and_scope': {'direct_ambient_clock_calls': clock_calls, 'actual_source_IO_calls_for_root_exact_grant_review': io_calls,
                        'no_time_default': 'No borrowed attest.sock64KiB/1s or guessed C9 call deadline. Trusted composition must configure frame_timeout_ms.',
                        'scope_tables_and_MANIFEST': 'ROOT exclusive; no suppression/grant added by author. New SOCKET checks may be blocked until coherent metadata.'},
    'not_accepted': ['Full SI6A/B6/IMAGE/Phase6', 'Permitted-brn positive kernel/container C-AT proof',
                     'Actual CLI process pipes/RSS/timeout enforcement', 'SF1/signed release/key pin startup',
                     'Trusted charter/get receiver and authority ledger', 'Deadline/role/episode/kind/PROBE adapter mapping',
                     'Actual Grok tool watcher/S09'],
    'pytest_executions': 0, 'native_executions': 0, 'Git_or_docs_edits': 0,
    'original_E0_job': {'session': 53913, 'pid': 47904, 'label': 'P5-E0-FINAL', 'relaunches': 0},
}
destination = BASE / 'source-ready.json'
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'path': str(destination), 'sha256': sha(destination),
                  'pins': pins, 'new_cases_static': sum(case_counts.values()),
                  'native_selection_sha256': sha(BASE / 'native-selection.json')}, indent=2))
