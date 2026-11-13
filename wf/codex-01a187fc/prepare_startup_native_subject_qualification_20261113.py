"""Frozen subject-only failed2 selectors and actually reached grant/session/request oracles."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-native-subject-qualification-v1'
H = '0c6aee68b3ae222a573e6b6302e2ed13b30fc5a7'
T = '9d88d7daadb893a1ccd3a1802bb85b035813318a'
NAME = 'tests/safebox/attestd/test_current_status_native_execution.py'
MF = 'src/trader_safebox/data/MANIFEST.toml'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
assert git('rev-parse', 'HEAD').decode().strip() == H and git('rev-parse', 'HEAD^{tree}').decode().strip() == T
assert not git('status', '--porcelain').strip()
inventory = [row.split(b'\t', 1)[1].decode('utf-8') for row in git('ls-tree', '-r', '-z', 'HEAD').split(b'\0') if row]
assert len(inventory) == 2513 and 'deploy/router/bootstrap.toml' not in inventory
assert sha((W / 'docs/spec/readme-answers.md').read_bytes()) == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
sourcepath = B / 'root-rpc-observation-qualification-v1/subject-fixture-preservation-v1/RESULT.json'
assert sha(sourcepath.read_bytes()) == '4d70c2b7eab47a430658f8ecb38b2d4aeb3f7293e97a9f013f2362112502ef1d'
source = json.loads(sourcepath.read_bytes())
assert source['head'] == H and source['tree'] == T and source['all321physical']
mfproofpath = sourcepath.with_name('MANIFEST_PROOF.json')
assert sha(mfproofpath.read_bytes()) == '47b2e6bb9466cbaf4912f0c98b92d1c1fc8cb3f1615fb708a7bcb8d978ff8f3f'
mfproof = json.loads(mfproofpath.read_bytes())
assert mfproof['row_count'] == 321 and mfproof['byte_inverse_exact'] and mfproof['deep_TOML_inverse_equal']
assert mfproof['all_other_fields_order_kinds_PIN_INVARIANT_locks_unchanged'] and mfproof['all321physical_hashes_match']
cp_path = B / 'root-rpc-observation-qualification-v1/subject-fixture-repair-v1/CHECKPOINT.json'
assert sha(cp_path.read_bytes()) == '35d2e4d5a22db39815907d7ec94184ae1b302aa873d499e9ffbce604712fc970'
cp = json.loads(cp_path.read_bytes())
reviewpath = B / 'integrated-review-v1/DELTA_SAFEBOX_NATIVE_SUBJECT_REVIEW.json'
assert sha(reviewpath.read_bytes()) == source['Rootsource_review'] == 'b5bcaaff18f42cde0ab6747fa2479ef8d212807e459225ed40a3490ad6146346'
assert json.loads(reviewpath.read_bytes())['status'] == 'SOURCE_ONLY_C0_SUBJECT_SETUP_NOT_RUNTIME_CURE'
basepath = B / 'root-homes-pin-repair-v1/rpc-observation-source-commit-v1/RESULT.json'
assert sha(basepath.read_bytes()) == '60985f374eda95929af201539eeb3c06c2f5000ae49fde9544981b96eb7270b1'
pins = json.loads(basepath.read_bytes())['source_pins']
pins[NAME], pins[MF] = source['source'], source['MF']
assert pins[NAME] == cp['source'][NAME]['sha256'] == '77c1f3653eb3ac68b98fa4dbad85bb77af035bb044000478dada17a4fefe09cc'
assert pins[MF] == '872f4133097f7d413527ee3a628afc69179bf869e131fd132361252a3ce30fb0'
assert len(pins) == 33 and all(sha((W / name).read_bytes()) == value for name, value in pins.items())
raw = git('show', H + ':' + NAME)
assert sha(raw) == pins[NAME]
tree = ast.parse(raw.decode('utf-8'))
fn_name = 'test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup'
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == fn_name]
assert len(functions) == 1 and len(functions[0].decorator_list) == 1
decorator = functions[0].decorator_list[0]
assert isinstance(decorator, ast.Call) and not decorator.keywords
assert ast.literal_eval(decorator.args[0]) == 'native_failure'
assert ast.literal_eval(decorator.args[1]) == ['open-eof', 'failed-cleanup']
function = functions[0]
frame_stores = [node for node in ast.walk(function) if isinstance(node, ast.Attribute) and node.attr == 'frame_timeout_ms' and isinstance(node.ctx, ast.Store)]
assert frame_stores == []
cleanup_stores = [node for node in ast.walk(function) if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Attribute) and node.targets[0].attr == 'cleanup_timeout_ms']
assert len(cleanup_stores) == 1 and ast.literal_eval(cleanup_stores[0].value) == 50
expected_oracles = [ast.parse(source).body[0] for source in ['assert rig.granted.is_set()', 'assert type(rig.pipes.native) is transport.HelperSession', 'assert len(rig.requests) == 1']]
trials = [node for node in ast.walk(function) if isinstance(node, ast.Try) and len(node.body) >= 4 and isinstance(node.body[0], ast.With) and all(ast.dump(node.body[index + 1]) == ast.dump(oracle) for index, oracle in enumerate(expected_oracles))]
assert len(trials) == 1
subject = trials[0]
assert len(subject.body[0].body) == 1
assert ast.dump(subject.body[0].body[0]) == ast.dump(ast.parse('await rig.service.execute(rig.profile, rig.check, cancel)').body[0])
for call in ast.walk(tree):
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize':
        names = ast.literal_eval(call.args[0])
        assert 'request' not in ([value.strip() for value in names.split(',')] if isinstance(names, str) else names)
assert not E.exists()
E.mkdir()
(E / 'SELECTORS.json').write_text(json.dumps([NAME + '::' + fn_name], indent=2) + '\n', encoding='utf-8')
preflight = {'head': H, 'tree': T, 'source_pins': pins, 'source_receipt_sha256': sha(sourcepath.read_bytes()),
             'manifest_proof_sha256': sha(mfproofpath.read_bytes()), 'checkpoint_sha256': sha(cp_path.read_bytes()),
             'Root_source_review_sha256': sha(reviewpath.read_bytes()), 'literal_functions': 1, 'literal_cases': 2,
             'native_failure_literals': ['open-eof', 'failed-cleanup'], 'reserved_request_absent': True,
             'no_selected_frame_override': frame_stores == [], 'cleanup_fault_budget_literal': 50,
             'required_subject_oracles_after_actual_execute': [ast.unparse(node) for node in expected_oracles],
             'subject_oracle_lines': [node.lineno for node in subject.body[1:4]],
             'scope': 'PREPARATION_ONLY_FAILED2_FIXTURE_SUBJECT_NO_PHYSICAL_ROOT_OR_REAL_ACCOUNT_AUTHORITY'}
(E / 'PREFLIGHT.json').write_text(json.dumps(preflight, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': H, 'tree': T, 'preflight_sha256': sha((E / 'PREFLIGHT.json').read_bytes()), 'selectors_sha256': sha((E / 'SELECTORS.json').read_bytes()), 'subject_oracles': preflight['required_subject_oracles_after_actual_execute']}))
