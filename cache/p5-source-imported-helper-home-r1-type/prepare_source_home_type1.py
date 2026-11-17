from pathlib import Path
import ast
import difflib
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '.cache/p5-source-imported-helper-home-r1-type'
B = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/candle-observer-r4-test1-integration-20261117-v1'
E = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/candle-completeness-observation-producer-preflight-v1/clock-callback-issuer-remedy-r4-v1/actual-r8-history-preparation-failure-v1/root-helper-defining-home-cause-r4-v1/source-remedy-home-r1-v1'
old_runner = R / '_wf/codex-01a187fc/run_current_candle_observer_base_shadow_type_job_v10_20261117.py'
new_runner = R / '_wf/codex-01a187fc/run_current_source_imported_helper_home_shadow_type_job_v11_20261117.py'

def xp(path):
    value = str(path)
    return path if value.startswith('\\\\?\\') else Path('\\\\?\\' + value.replace('/', '\\'))

def read(path):
    return xp(path).read_bytes()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def write(path, raw):
    path = xp(path)
    assert not path.exists(), str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)

def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')

old_raw = read(old_runner)
assert sha(old_raw) == '141bc3325dc461403aae79ae8d9acb819249ae87bbcb5965da5dce3be6c80acb'
integration_raw = read(B / 'SOURCE_INTEGRATION.json')
assert sha(integration_raw) == '1ae9801fef989bd59d360fd2cdd3752583ed3eb20c1b7835907cb8c90e4d4105'
integration = json.loads(integration_raw)
base_raw = read(B / 'STATIC_PHYSICAL2112_AFTER.json')
assert sha(base_raw) == integration['static2112_map_sha256'] == '3e8cf62d77ddfffdc79bf7c7cb821c42c60952391c4838e6c8eedd02232a3cd1'
base = json.loads(base_raw)
assert len(base['physical2112']) == 2112
assert base['physical_integration_source_only_not_a_whole_type_or_runtime_gate'] is True
freeze_raw = read(E / 'SOURCE_FREEZE.json')
assert sha(freeze_raw) == '38502f0d4a88eb59fdaf32480eb59548358b763a30845ac54e29a18849d9896c'
freeze = json.loads(freeze_raw)
source = 'src/trader/admin/ctl/market_source.py'
row = freeze['files'][source]
assert freeze['source_count'] == 1
assert base['physical2112'][source]['sha256'] == row['before_sha256'] == 'f2ff92b46ea4c376096ca627e5ffe9b31a38ee47528a483030e850585d5d75da'
assert base['physical2112']['tests/unit/ctl/test_stage_a_wiring.py']['sha256'] == '97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'
delivery = read(Path(row['delivery']))
assert sha(delivery) == row['after_sha256'] == 'a07cf40e0deb6d82af7a1d2aee6c8d1b6a233a3796169796e8329e9d49ba026b'
assert sha(read(R / '.cache/p5-factory-r5-type4/TOOL_IDENTITY.json')) == '4a7ee55e6ae9d90c17bd4f6cee63a0b2b0a97b57ebad80abed09ec20e7e6ff00'
changes = [
 ('candle-observer-r3-test1-integration-20261117-v1', 'candle-observer-r4-test1-integration-20261117-v1'),
 ('51aab910b832632dfa6f1eb6c34ba21c59539a752312905b4abb67b2aa6a3de8', '1ae9801fef989bd59d360fd2cdd3752583ed3eb20c1b7835907cb8c90e4d4105'),
 ('6f2d5fcab93d3b61c90835b456ad7f7454738149e87b058032678558b508a95c', '3e8cf62d77ddfffdc79bf7c7cb821c42c60952391c4838e6c8eedd02232a3cd1'),
 ('3ed00c2cc254c7a4823e3f813a8fc806873429e621b5a4c280985dab32af07e0', integration['source_freeze']),
 ('b6abbf59803eca3e44edf77b1638c85152c6fd7a01b71d1746c4e13e7c1b54e2', integration['actual_type1']),
 ('ab3b993b150f8f42ab9f127855d8a100a432858028b123582cad266d6630ddaa', integration['independent_review']),
 ('actual current physical static context changed since Candle observer R3 physical integration', 'actual current physical static context changed since Candle observer R4 physical integration'),
]
text = old_raw.decode('utf-8')
for old, new in changes:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
new_raw = text.encode('utf-8')
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1, new
    inverse = inverse.replace(new, old)
assert inverse.encode('utf-8') == old_raw
old_ast = ast.parse(old_raw)
new_ast = ast.parse(new_raw)
old_functions = {node.name: ast.dump(node, include_attributes=False) for node in old_ast.body if isinstance(node, ast.FunctionDef)}
new_functions = {node.name: ast.dump(node, include_attributes=False) for node in new_ast.body if isinstance(node, ast.FunctionDef)}
assert old_functions['save'] == new_functions['save']
assert old_functions['capture'] != new_functions['capture']
assert text.count('changed since Candle observer R4 physical integration') == 1
assert next(node for node in old_ast.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'xp' for t in node.targets)).value is not None
old_xp = next(node for node in old_ast.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'xp' for t in node.targets))
new_xp = next(node for node in new_ast.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'xp' for t in node.targets))
assert ast.dump(old_xp, include_attributes=False) == ast.dump(new_xp, include_attributes=False)
compile(new_raw, str(new_runner), 'exec')
write(new_runner, new_raw)
short = D / 'shadows/source0.py'
write(short, delivery)
assert read(short) == read(Path(row['delivery']))
job = {
 'context_only_shadows': [],
 'label': 'SOURCE_IMPORTED_HELPER_HOME_R1_FIRST_ONE_STRICT_TYPE',
 'output_directory': str(D),
 'phase5': 'OPEN',
 'physical_base_integration_sha256': sha(integration_raw),
 'runtime': False,
 'shadows': {source: {'after_sha256': row['after_sha256'], 'before_sha256': row['before_sha256'], 'original_delivery_path': row['delivery'], 'short_shadow_path': str(short)}},
 'source_freeze_sha256': sha(freeze_raw),
 'targets': [source],
}
job_raw = encode(job)
write(D / 'JOB.json', job_raw)
patch = ''.join(difflib.unified_diff(old_raw.decode('utf-8').splitlines(True), text.splitlines(True), fromfile=old_runner.name, tofile=new_runner.name))
write(D / 'RUNNER_BASE_ONLY.patch', patch.encode('utf-8'))
proof = {
 'old_runner': {'path': str(old_runner), 'sha256': sha(old_raw)},
 'new_runner': {'path': str(new_runner), 'sha256': sha(new_raw)},
 'whole_raw_inverse': True,
 'changes': [{'old': old, 'new': new} for old, new in changes],
 'only_base_receipt_directory_hashes_and_mismatch_label_changed': True,
 'save_function_exact': True,
 'capture_only_error_string_change': True,
 'idempotent_NT_prefix_assignment_AST_exact': True,
 'targets_only_owned_source': True,
 'target_count': 1,
 'shadow_count': 1,
 'same_2112_public_context_schema_tools_config_argv_identity_protocol': True,
 'no_capture_or_Mypy_executed': True,
}
write(D / 'RUNNER_SCOPE_PROOF.json', encode(proof))
prep = {
 'status': 'PREPARED_NOT_EXECUTED_WAIT_ROOT_RELEASE',
 'expected_current_head_from_Root': '06df2260cb226aef3ccda8058334c2e7f65a040b',
 'runner': {'path': str(new_runner), 'sha256': sha(new_raw)},
 'job': {'path': str(D / 'JOB.json'), 'sha256': sha(job_raw)},
 'source_freeze': {'path': str(E / 'SOURCE_FREEZE.json'), 'sha256': sha(freeze_raw)},
 'base_integration': {'path': str(B / 'SOURCE_INTEGRATION.json'), 'sha256': sha(integration_raw)},
 'base_static2112': {'path': str(B / 'STATIC_PHYSICAL2112_AFTER.json'), 'sha256': sha(base_raw)},
 'runner_scope_proof_sha256': sha(read(D / 'RUNNER_SCOPE_PROOF.json')),
 'argv': ['C:/Python314/python.exe', '-I', str(new_runner), '--root-execute-job', str(D / 'JOB.json')],
 'prior_results_preserved': True,
 'runtime': False,
 'Mypy': 'UNRUN',
 'physical_source_changes': False,
}
write(D / 'PREPARATION.json', encode(prep))
print(json.dumps({'runner_sha256': sha(new_raw), 'JOB_sha256': sha(job_raw), 'PREPARATION_sha256': sha(read(D/'PREPARATION.json')), 'PROOF_sha256': sha(read(D/'RUNNER_SCOPE_PROOF.json')), 'PATCH_sha256': sha(read(D/'RUNNER_BASE_ONLY.patch')), 'directory': str(D)}, indent=2))
