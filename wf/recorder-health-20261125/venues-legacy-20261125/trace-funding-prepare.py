"""Prepare one diagnostic-only funding substage trace; never execute SSH here."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

WF = Path(__file__).parent
VEN = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/okx-funding-batch-20261125')
BASE = VEN / 'runtime-observations/official-deploy-r23-observer.py'
raw = BASE.read_bytes()
assert len(raw) == 44373 and hashlib.sha256(raw).hexdigest() == '249ddd7fbcc0ee8079b3cfd23e0f1682f14f3734c6c2f261566e846bd6283820'
original_template = WF / 'venues_runtime_observation.py'
original_caller = WF / 'capture_venues_runtime.py'
assert hashlib.sha256(original_template.read_bytes()).hexdigest() == 'a21f033a68b3c644741412ce7b025f93b7845e09a466dbc71fb340a203028e39'
assert hashlib.sha256(original_caller.read_bytes()).hexdigest() == '398e2a16b84e0bac893aa4cf1399f7baa6bc1e0a9bafe981757bf00527c6f3ff'
source = raw.decode('utf-8')
old_tree = ast.parse(source)
bindings = next(ast.literal_eval(node.value) for node in old_tree.body if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'BINDINGS' for target in node.targets))
prior = bindings['venues_before']['funding']
keys = [row['key'] for row in prior['samples'] if 'prefix_sha256' in row]
assert keys == ['okx/funding/ALLSWAP/allswap-fundingrates-2021-09-01.zip',
                'okx/funding/ALLSWAP/allswap-fundingrates-2026-11-23.zip']
assert bindings['evidence']['venues_before']['sha256'] == '514ec8a50024caa8e18da64824e6d9ea4222e0997f34ad4c88da85e63f6e76a6'
assert source.count('if not isinstance(BINDINGS, dict):\n') == 1
prefix = source.split('if not isinstance(BINDINGS, dict):\n', 1)[0]
assert prefix.count('import stat\n') == 1
prefix = prefix.replace('import stat\n', 'import stat\nimport sys\n', 1)
extra = '''_TF_MARKERS = 0
_TF_FIXED = frozenset(str(STATE / name) for name in (
    'okx-funding-patch.json', 'okx-funding.summary.json', 'okx-candles_1m.jsonl',
    'okx-funding.jsonl', 'okx-funding.done.jsonl'))
_TF_OLD_KEYS = frozenset(OLD_KEYS_LITERAL)
_TF_SNAPSHOT = snapshot
_TF_SMALL = small
_TF_JSONLINES = jsonlines
_TF_PATH = funding_path
_TF_SAMPLE = funding_sample


def _tf_event(stage):
    global _TF_MARKERS
    if _TF_MARKERS < 56:
        print(json.dumps({'trace_stage': str(stage)[:180],
                          'utc': dt.datetime.now(dt.UTC).isoformat(),
                          'monotonic_ns': time.monotonic_ns()}), file=sys.stderr, flush=True)
    _TF_MARKERS += 1


def _tf_snapshot(path, limit):
    if str(path) not in _TF_FIXED:
        return _TF_SNAPSHOT(path, limit)
    _tf_event('SNAPSHOT_BEGIN:' + str(path))
    try:
        return _TF_SNAPSHOT(path, limit)
    finally:
        _tf_event('SNAPSHOT_END:' + str(path))


def _tf_small(path, limit=65536):
    if str(path) not in _TF_FIXED:
        return _TF_SMALL(path, limit)
    _tf_event('SMALL_BEGIN:' + str(path))
    try:
        return _TF_SMALL(path, limit)
    finally:
        _tf_event('SMALL_END:' + str(path))


def _tf_jsonlines(path):
    if str(path) not in _TF_FIXED:
        return _TF_JSONLINES(path)
    _tf_event('JSONLINES_BEGIN:' + str(path))
    try:
        return _TF_JSONLINES(path)
    finally:
        _tf_event('JSONLINES_END:' + str(path))


def _tf_path(key):
    if key not in _TF_OLD_KEYS:
        return _TF_PATH(key)
    _tf_event('FUNDING_PATH_BEGIN:' + key)
    try:
        return _TF_PATH(key)
    finally:
        _tf_event('FUNDING_PATH_END:' + key)


def _tf_sample(key, records, old=None):
    if key not in _TF_OLD_KEYS:
        return _TF_SAMPLE(key, records, old)
    _tf_event('FUNDING_SAMPLE_BEGIN:' + key)
    try:
        return _TF_SAMPLE(key, records, old)
    finally:
        _tf_event('FUNDING_SAMPLE_END:' + key)


# Original bodies remain identical. Only these diagnostic lookup wrappers are installed.
snapshot = _tf_snapshot
small = _tf_small
jsonlines = _tf_jsonlines
funding_path = _tf_path
funding_sample = _tf_sample
_tf_event('FUNDING_ONLY_BEGIN')
try:
    funding = funding_data(BINDINGS['venues_before']['funding'])
except (OSError, ValueError, KeyError, TypeError) as exc:
    funding = {'status': 'UNVERIFIED_BOUNDED_METADATA_ERROR', **error(exc)}
_tf_event('FUNDING_ONLY_END')
print(json.dumps({'format': 1, 'kind': 'VENUES_FUNDING_SUBSTAGE_TRACE_DIAGNOSTIC_ONLY',
                  'activation_or_final_proof_eligible': False, 'funding_call_returned': True,
                  'funding_metadata_error': funding.get('status') == 'UNVERIFIED_BOUNDED_METADATA_ERROR',
                  'result_field_count': len(funding), 'selected_old_file_count': len(_TF_OLD_KEYS),
                  'raw_file_or_manifest_contents_emitted': False}))
'''.replace('OLD_KEYS_LITERAL', repr(keys))
traced = (prefix + extra).encode('utf-8')
new_tree = ast.parse(traced)
compile(traced, '<metadata-funding-trace>', 'exec')
old_functions = {node.name: node for node in old_tree.body if isinstance(node, ast.FunctionDef)}
new_functions = {node.name: node for node in new_tree.body if isinstance(node, ast.FunctionDef)}
held = {}
for name, old in old_functions.items():
    old_bytes = ast.get_source_segment(source, old).encode('utf-8')
    new_bytes = ast.get_source_segment(traced.decode('utf-8'), new_functions[name]).encode('utf-8')
    assert old_bytes == new_bytes and ast.dump(old) == ast.dump(new_functions[name])
    held[name] = hashlib.sha256(old_bytes).hexdigest()
assert len(held) == 12
assert ast.dump(old_functions['funding_data']) == ast.dump(new_functions['funding_data'])
new_bindings = next(ast.literal_eval(node.value) for node in new_tree.body if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == 'BINDINGS' for target in node.targets))
assert new_bindings == bindings
active_calls = []
for node in new_tree.body:
    if not isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        active_calls += [call.func.id for call in ast.walk(node) if isinstance(call, ast.Call)
                         and isinstance(call.func, ast.Name)]
assert not any(name in active_calls for name in ('process', 'venues_owner', 'known_log', 'snapshot', 'small', 'jsonlines'))
assert active_calls.count('funding_data') == 1
observer = WF / 'trace-funding-observer.py'
with observer.open('xb') as stream:
    stream.write(traced)
n, expected_sha = len(traced), hashlib.sha256(traced).hexdigest()
assert n <= 65536
old_driver = (WF / 'trace-driver-r23.py').read_bytes()
assert hashlib.sha256(old_driver).hexdigest() == '81dff54526f0b1b1b6bc4292986297c15384763e01ea6acf79296ea27334cf75'
driver = old_driver.decode('utf-8').replace('N = 45343\n', 'N = ' + str(n) + '\n', 1)
driver = driver.replace("EXPECTED_SHA256 = '8ed516f38c02dfe1263f7c8e4c179b7ca99747154a38d1ea31a0618a1388c667'",
                        "EXPECTED_SHA256 = '" + expected_sha + "'", 1)
driver = driver.replace('<venues-readonly-trace-r23>', '<venues-funding-substage-trace>')
driver_path = WF / 'trace-funding-driver.py'
with driver_path.open('xb') as stream:
    stream.write(driver.encode('utf-8'))
compile(driver, str(driver_path), 'exec')
old_capture = (WF / 'trace-capture.py').read_bytes()
assert hashlib.sha256(old_capture).hexdigest() == 'ce4d2562998a33ab0eeaa5aa6f54730463187b64d8b1cd4cc6c0189963338b69'
capture = old_capture.decode('utf-8').replace("SOURCE = WF / 'trace-observer-r23.py'", "SOURCE = WF / 'trace-funding-observer.py'")
capture = capture.replace("DRIVER = WF / 'trace-driver-r23.py'", "DRIVER = WF / 'trace-funding-driver.py'")
capture = capture.replace("('trace-' + args.label", "('trace-funding-' + args.label")
capture = capture.replace('VENUES_READONLY_STAGE_TRACE_DIAGNOSTIC_ONLY', 'VENUES_FUNDING_SUBSTAGE_TRACE_DIAGNOSTIC_ONLY')
capture = capture.replace('ONE reviewed readonly trace', 'ONE reviewed readonly funding trace')
capture_path = WF / 'trace-funding-capture.py'
with capture_path.open('xb') as stream:
    stream.write(capture.encode('utf-8'))
compile(capture, str(capture_path), 'exec')
proof = {'kind': 'PREPARED_FUNDING_ONLY_SUBSTAGE_DIAGNOSTIC_NO_EXECUTION',
         'activation_or_final_proof_eligible': False,
         'actual_first_location': {'trace_result': str(VEN / 'triage/trace-trace-r23-one.result.json'),
                                   'sha256': '9809064c5a996101374f11942dae952ce3b697a919222d76b309194590d0182d',
                                   'observed': 'THIS run entered FUNDING_BEGIN with no END; other earlier outcomes have no inferred cause.'},
         'exact_original_reader': {'path': str(BASE), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()},
         'all_12_original_functions_byte_AST_held': held,
         'original_funding_data_body_unchanged': True, 'all_r23_data_bindings_held': True,
         'actual_prior_funding_binding': bindings['evidence']['venues_before'],
         'active_top_level_calls_excluding_function_bodies': active_calls,
         'known_process_13_read_loop_removed_not_repeated': True,
         'source3_owner2_log_reads_not_repeated': True,
         'fixed_metadata_paths': ['/data/archive/manifests/' + name for name in (
             'okx-funding-patch.json', 'okx-funding.summary.json', 'okx-candles_1m.jsonl',
             'okx-funding.jsonl', 'okx-funding.done.jsonl')],
         'only_traced_data_file_keys': keys,
         'scope_of_wrappers': 'Original calls are delegated unchanged; only fixed5metadata paths and2actualoldsample keys emit nestedmarkers. Other original monthlypresence/sampleselection behavior is not changed or expanded.',
         'stderr_markers': {'reader_cap': 56, 'driver_cap': 7, 'total_cap': 63,
                            'expected_current_reader_markers': 30, 'fields': 'stage+fixedpublicpath/key+UTC+monotonic_ns only; no file data, environment or secrets'},
         'stdout': 'diagnostic completion/error-status counts only, no rawfunding/manifest payload and never an ordinary activationpacket',
         'files': {path.name: {'path': str(path), 'bytes': path.stat().st_size,
                               'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
                   for path in (observer, driver_path, capture_path)},
         'reviewed_driver_pattern_only_deltas': 'fixedN/hash and diagnosticcompilefilename',
         'reviewed_capture_pattern_only_deltas': 'diagnosticfilepaths/outputprefix/kind/title; branch/elapsed/rawstream/shlex/20connect35remote60host unchanged',
         'wrapper_and_entry_source': extra,
         'capture_context_diff': '\n'.join(difflib.unified_diff(old_capture.decode('utf-8').splitlines(), capture.splitlines(), fromfile='reviewed-trace-capture', tofile='funding-context', n=0)),
         'driver_context_diff': '\n'.join(difflib.unified_diff(old_driver.decode('utf-8').splitlines(), driver.splitlines(), fromfile='reviewed-trace-driver', tofile='funding-context', n=0)),
         'bounds_seconds': {'connect': 20, 'remote': 35, 'host': 60},
         'usage_after_SAME_review_solehealthagent_only': 'C:/Python314/python.exe -I ' + str(capture_path) + ' one --capture',
         'interpretation': ['SMALL_BEGIN/SNAPSHOT_BEGIN distinguish metadataopen/read from decoding.',
                            'SNAPSHOT_END withoutJSONLINES_END identifies the intervening JSONlinesprocessing interval, not a proved rootcause.',
                            'AllJSONLINES_END before nextselectedpath/sample marker bounds the unchangedfunding_data computation/knownmonthlymetadata interval.',
                            'FUNDING_PATH_BEGIN/END andFUNDING_SAMPLE_BEGIN/END isolate the two actualoldfile path/metadata/read/hash boundaries.',
                            'No result is backdated onto any other failed/successfulattempt.'],
         'execution_performed': False, 'SSH_effects_or_producttests_performed': False}
out = WF / 'trace-funding-preparation.json'
with out.open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
triage = VEN / 'triage'
with (triage / 'trace-funding-preparation.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
print(json.dumps({'proof': str(out), 'proof_sha256': hashlib.sha256(out.read_bytes()).hexdigest(),
                  'source_N': n, 'observer_sha256': expected_sha,
                  'files': proof['files'], 'execution_performed': False}))
