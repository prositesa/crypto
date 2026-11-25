"""Metadata-only trace preparation from the exact44373-byte failed r23 cohort."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

WF = Path(__file__).parent
VEN = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/okx-funding-batch-20261125')
BASE = VEN / 'runtime-observations/official-deploy-r23-observer.py'
TEMPLATE = WF / 'venues_runtime_observation.py'
OLD_CALLER = WF / 'capture_venues_runtime.py'
raw = BASE.read_bytes()
assert len(raw) == 44373 and hashlib.sha256(raw).hexdigest() == '249ddd7fbcc0ee8079b3cfd23e0f1682f14f3734c6c2f261566e846bd6283820'
assert hashlib.sha256(TEMPLATE.read_bytes()).hexdigest() == 'a21f033a68b3c644741412ce7b025f93b7845e09a466dbc71fb340a203028e39'
assert hashlib.sha256(OLD_CALLER.read_bytes()).hexdigest() == '398e2a16b84e0bac893aa4cf1399f7baa6bc1e0a9bafe981757bf00527c6f3ff'
source = raw.decode('utf-8')
base_tree = ast.parse(source)
bindings = next(ast.literal_eval(node.value) for node in base_tree.body if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'BINDINGS' for target in node.targets))
assert len(bindings['known_workers']) == 13 and bindings['known_workers'][0]['before']['pid'] == 14050
helper = '''_TRACE_COUNT = 0


def _trace_event(stage):
    global _TRACE_COUNT
    if _TRACE_COUNT < 48:
        print(json.dumps({'trace_stage': str(stage)[:120],
                          'utc': dt.datetime.now(dt.UTC).isoformat(),
                          'monotonic_ns': time.monotonic_ns()}), file=sys.stderr, flush=True)
    _TRACE_COUNT += 1


def _trace_venues_owner(name):
    _trace_event('VENUES_OWNER_BEGIN:' + name)
    value = venues_owner(name)
    _trace_event('VENUES_OWNER_END:' + name)
    return value


def _trace_known_log(prior):
    _trace_event('KNOWN_LOG_BEGIN')
    value = known_log(prior)
    _trace_event('KNOWN_LOG_END')
    return value


'''

def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)

replace('import stat\n', 'import stat\nimport sys\n')
replace('if not isinstance(BINDINGS, dict):\n', helper + 'if not isinstance(BINDINGS, dict):\n')
replace("for name, limit in (('venues.py', 262144), ('start-venues.sh', 65536), ('restart-venues.sh', 65536)):\n    try:",
        "for name, limit in (('venues.py', 262144), ('start-venues.sh', 65536), ('restart-venues.sh', 65536)):\n    _trace_event('SOURCE_BEGIN:' + name)\n    try:")
replace('        source_hashes[name] = error(exc)\npreservation = []',
        "        source_hashes[name] = error(exc)\n    _trace_event('SOURCE_END:' + name)\npreservation = []")
replace("    current = process(old['pid'], Path(item['lock_path']))",
        "    _trace_event('PROCESS_BEGIN:' + item['name'] + ':' + str(old['pid']))\n    current = process(old['pid'], Path(item['lock_path']))\n    _trace_event('PROCESS_END:' + item['name'] + ':' + str(old['pid']))")
replace("try:\n    funding = funding_data(before.get('funding', {}))",
        "_trace_event('FUNDING_BEGIN')\ntry:\n    funding = funding_data(before.get('funding', {}))")
replace("    funding = {'status': 'UNVERIFIED_BOUNDED_METADATA_ERROR', **error(exc)}\npacket =",
        "    funding = {'status': 'UNVERIFIED_BOUNDED_METADATA_ERROR', **error(exc)}\n_trace_event('FUNDING_END')\npacket =")
replace("[venues_owner(name) for name in ('.venues-loop.lock', '.venues.lock')]",
        "[_trace_venues_owner(name) for name in ('.venues-loop.lock', '.venues.lock')]")
replace("'venues_log': known_log(before.get('venues_log', {}))",
        "'venues_log': _trace_known_log(before.get('venues_log', {}))")
traced = source.encode('utf-8')
tree = ast.parse(traced)
compile(traced, '<metadata-trace>', 'exec')
original_functions = {node.name: node for node in base_tree.body if isinstance(node, ast.FunctionDef)}
new_functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
held = {}
for name, node in original_functions.items():
    before = ast.get_source_segment(raw.decode('utf-8'), node).encode('utf-8')
    after = ast.get_source_segment(source, new_functions[name]).encode('utf-8')
    assert before == after and ast.dump(node) == ast.dump(new_functions[name])
    held[name] = hashlib.sha256(before).hexdigest()

class RemoveTrace(ast.NodeTransformer):
    def visit_Import(self, node):
        return None if len(node.names) == 1 and node.names[0].name == 'sys' else node
    def visit_FunctionDef(self, node):
        return None if node.name.startswith('_trace_') else node
    def visit_Assign(self, node):
        if any(isinstance(target, ast.Name) and target.id == '_TRACE_COUNT' for target in node.targets):
            return None
        return self.generic_visit(node)
    def visit_Expr(self, node):
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == '_trace_event':
            return None
        return self.generic_visit(node)
    def visit_Call(self, node):
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id in ('_trace_venues_owner', '_trace_known_log'):
            node.func.id = {'_trace_venues_owner': 'venues_owner', '_trace_known_log': 'known_log'}[node.func.id]
        return node

assert ast.dump(RemoveTrace().visit(ast.parse(traced))) == ast.dump(base_tree)
observer = WF / 'trace-observer-r23.py'
with observer.open('xb') as stream:
    stream.write(traced)
expected_sha = hashlib.sha256(traced).hexdigest()
n = len(traced)
assert n <= 65536
driver_text = '''import datetime as dt, hashlib, json, sys, time
def marker(stage, **values):
    print(json.dumps({'trace_frame': stage, 'utc': dt.datetime.now(dt.UTC).isoformat(),
                      'monotonic_ns': time.monotonic_ns(), **values}), file=sys.stderr, flush=True)
marker('PYTHON_BEGIN')
N = SOURCE_LENGTH_PLACEHOLDER
EXPECTED_SHA256 = 'SOURCE_SHA_PLACEHOLDER'
chunks = []
received = 0
progress = 0
while received < N:
    chunk = sys.stdin.buffer.read(min(16384, N - received))
    if not chunk:
        break
    chunks.append(chunk)
    received += len(chunk)
    if progress < 4:
        marker('STDIN_PROGRESS', received=received, expected=N)
        progress += 1
payload = b''.join(chunks)
marker('STDIN_N', received=len(payload), expected=N, sha256=hashlib.sha256(payload).hexdigest())
extra = sys.stdin.buffer.read(1)
marker('STDIN_EOF', extra_bytes=len(extra), eof=(extra == b''))
if len(payload) != N or extra or hashlib.sha256(payload).hexdigest() != EXPECTED_SHA256:
    raise RuntimeError('Diagnostic stdin framing/hash differs; original reader not executed')
exec(compile(payload, '<venues-readonly-trace-r23>', 'exec'), {'__name__': '__main__'})
'''.replace('SOURCE_LENGTH_PLACEHOLDER', str(n)).replace('SOURCE_SHA_PLACEHOLDER', expected_sha)
driver = WF / 'trace-driver-r23.py'
with driver.open('xb') as stream:
    stream.write(driver_text.encode('utf-8'))
compile(driver_text, str(driver), 'exec')
proof = {'kind': 'PREPARED_DIAGNOSTIC_ONLY_NO_SSH_OR_EFFECTS',
         'activation_or_final_proof_eligible': False,
         'failed_cohort': {'path': str(BASE), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()},
         'original_template_sha256': hashlib.sha256(TEMPLATE.read_bytes()).hexdigest(),
         'original_caller_sha256': hashlib.sha256(OLD_CALLER.read_bytes()).hexdigest(),
         'traced_observer': {'path': str(observer), 'bytes_N': n, 'sha256': expected_sha},
         'driver': {'path': str(driver), 'sha256': hashlib.sha256(driver.read_bytes()).hexdigest()},
         'trace_caller': {'path': str(WF / 'trace-capture.py'), 'sha256': hashlib.sha256((WF / 'trace-capture.py').read_bytes()).hexdigest()},
         'all_original_functions_byte_and_AST_held': held,
         'whole_reader_AST_held_after_removing_only_trace_nodes': True,
         'actual_13_bindings_held': True, 'actual_baseline_evidence': bindings['evidence'],
         'bounds_seconds': {'connect': 20, 'remote': 35, 'host': 60},
         'framing': {'chunk_bytes': 16384, 'progress_markers_max': 4, 'exact_read_bytes_N': n,
                     'extra_EOF_probe_bytes': 1, 'reader_exec_only_after_observed_EOF_and_exact_hash': True},
         'stderr_bounds': {'reader_markers_max': 48, 'expected_actual_reader_markers': 40, 'driver_markers_max': 7},
         'unified_diff_no_context': '\n'.join(difflib.unified_diff(raw.decode('utf-8').splitlines(), source.splitlines(), fromfile='actual-r23-44373', tofile='traced-same-binding', n=0)),
         'usage_prepare_only': 'C:/Python314/python.exe -I ' + str(WF / 'trace-capture.py') + ' trace-r23-prepared',
         'usage_after_SAME_review_sole_executor_only': 'C:/Python314/python.exe -I ' + str(WF / 'trace-capture.py') + ' trace-r23-one --capture',
         'interpretation': ['No PYTHON_BEGIN leaves transport/remote-start/capture unresolved.',
                            'PYTHON_BEGIN/progress withoutSTDIN_N localizes before the complete known payload arrives.',
                            'ExactSTDIN_N withoutSTDIN_EOF localizes the one-byte actualEOF observation; reader not yet execed.',
                            'AfterSTDIN_EOFtrue, lastBEGIN without matchingEND identifies the entered reader stage only, not a proved underlying cause.',
                            'All read stages ending does not by itself prove final stdout transfer; raw bytes and actualSSHbranch remain authoritative.'],
         'execution_performed': False}
with (WF / 'trace-preparation.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
triage = VEN / 'triage'
triage.mkdir(exist_ok=True)
with (triage / 'trace-preparation.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
print(json.dumps({'proof': str(WF / 'trace-preparation.json'), 'proof_sha256': hashlib.sha256((WF / 'trace-preparation.json').read_bytes()).hexdigest(),
                  'observer_sha256': expected_sha, 'bytes_N': n,
                  'driver_sha256': hashlib.sha256(driver.read_bytes()).hexdigest(),
                  'original_functions_held': len(held), 'execution_performed': False}))
