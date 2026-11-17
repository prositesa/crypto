from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-native-paper-default-factory-r17-v1\default-bootstrap-b3-v1\constructive-birth4-v1\original-universe-producer-observer2-test1-v1')
T = E / 'typing-r2-v1'
D = R / '.cache/p5-original-universe-producer-observer2-type2'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
freeze_path = T / 'SOURCE_FREEZE.json'
freeze_raw = freeze_path.read_bytes()
assert sha(freeze_raw) == '1815b5e098cdd06f366fc47486ffb7afb36c9cb89862f402e371571dc913aa0b'
freeze = json.loads(freeze_raw)
for field in ('delta', 'projection', 'raw_inverse', 'selectors', 'ruff', 'format'):
    item = freeze[field]
    raw = (T / Path(item['path']).name).read_bytes()
    assert sha(raw) == item['sha256'] and len(raw) == item['bytes']
name = 'tests/unit/service/test_default_paper_execution.py'
original = (E / 'candidate' / name).read_bytes()
new_path = T / 'candidate' / name
new = new_path.read_bytes()
assert sha(original) == 'b921b308bbfdd5638090be2e6ce073f4e3e847defeb2dab764fae6d779a9a345'
assert sha(new) == '8362a456b014b0d544c50f6ac7f5a95029b3f40717b39967fc01fa03441369eb'
old_guard = b'        if data and self.native_type(data[0]) is str and self.starts(data[0], "INVALID"):\n'
start = new.index(b'        if (\n            data\n            and self.native_type(data[0]) is str\n')
end = new.index(b'            self.invalid[role] += 1', start)
new_guard = new[start:end]
assert original.count(old_guard) == 1 and original.replace(old_guard, new_guard) == new
old_tree, new_tree = ast.parse(original.decode('utf-8')), ast.parse(new.decode('utf-8'))
old_class = next(n for n in old_tree.body if isinstance(n, ast.ClassDef) and n.name == '_OriginalUniverseProducerObservation')
new_class = next(n for n in new_tree.body if isinstance(n, ast.ClassDef) and n.name == '_OriginalUniverseProducerObservation')
old_record = next(n for n in old_class.body if isinstance(n, ast.FunctionDef) and n.name == 'record')
new_record = next(n for n in new_class.body if isinstance(n, ast.FunctionDef) and n.name == 'record')
old_if = next(n for n in old_record.body if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp) and len(n.test.values) == 3)
new_if = next(n for n in new_record.body if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp) and len(n.test.values) == 3)
assert ast.dump(old_if.test.values[0]) == ast.dump(new_if.test.values[0])
assert ast.dump(old_if.test.values[1]) == ast.dump(new_if.test.values[1])
new_if.test = old_if.test
assert ast.dump(new_tree, include_attributes=False) == ast.dump(old_tree, include_attributes=False)
invalid = {n.value for n in ast.walk(old_class) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith('INVALID')}
invalid.remove('INVALID_OWNER_OR_LOOKUP')
invalid.remove('INVALID_CHILDREN')
invalid.remove('INVALID_TASK_KIND')
invalid.remove('INVALID')
expected = {'INVALID_RETURN', 'INVALID_ERROR', 'INVALID_ERROR_DATA', 'INVALID_ERROR_FIELDS', 'INVALID_UPDATE'}
assert invalid == expected
heads = [True, False, *expected, 'USD_M', 'COIN_M', 'UNKNOWN_VENUE', 'OTHER_OPERATION', 'MarketRestError', 'ValueError', 'TypeError', 'RuntimeError', 'AssertionError', 'CancelledError', 'OTHER_EXCEPTION']
assert all((type(x) is str and x.startswith('INVALID')) == (type(x) is str and x in expected) for x in heads)
compile(new.decode('utf-8'), name, 'exec')
review_dir = T / 'independent-typing-delta-review-v1'
review_dir.mkdir(exist_ok=False)
review = {'status': 'CLOSED0_SOURCE_ONLY', 'candidate_sha256': sha(new), 'freeze_sha256': sha(freeze_raw), 'whole_RAW_inverse_one_expression': True, 'whole_AST_inverse_one_expression': True, 'guard_order_native_str_exact_unchanged': True, 'fixed_current_producer_data_head_census': heads, 'equivalence_scope': 'ONLY currently emitted fixed heads; not arbitrary strings or new future row kinds', 'prior_whole_source_review': '5d09d85ac22ffe2afec7767f992ce965dceee4073e3c38a959eeb2cfe169b74d', 'prior_whole_inverse': '8dfa4239f000463aafb94a9b286759faa29ca2a01efb9341c6bf6f228de32565', 'prior_actual_RED': '0d4890d5966016a4586f62aa23700c05113ff3da6a262256cd6006e1d3dd4e48', 'other_source_lifetime_oracles': 'BYTEEXACT prior review reused', 'runtime': 'UNRUN', 'reviewer': 'postcommit_controls independent of author'}
review_raw = json.dumps(review, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
review_path = review_dir / 'INDEPENDENT_TYPING_DELTA_REVIEW.json'
with review_path.open('xb') as file:
    file.write(review_raw)
runner = R / '_wf/codex-01a187fc/run_current_native_readiness_observer_type1_v14_20261117.py'
assert sha(runner.read_bytes()) == '687f52500a14b6815884d37e641673a2260b48564a3ead65218a003f4fd6e00e'
runner_tree = ast.parse(runner.read_text(encoding='utf-8'))
base = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/native-execution-birth8-factory20-integration-20261117-v1'
for var, file_name in [('base_result', 'SOURCE_INTEGRATION.json'), ('base_map', 'STATIC_PHYSICAL2115_AFTER.json')]:
    actual = json.loads((base / file_name).read_bytes())
    keys = {n.slice.value for n in ast.walk(runner_tree) if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == var and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str)}
    assert keys <= set(actual)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env, text=True).strip()
tree = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD^{tree}'], cwd=W, env=env, text=True).strip()
assert (head, tree) == ('842a4624fbd31072e0f6ebaa2a6705eefa80f5f6', '4cc85d7a5d648b5dd2874feb20b855aac1aa7760')
assert not D.exists()
(D / 'shadows').mkdir(parents=True)
short = D / 'shadows/observer2.py'
short.write_bytes(new)
old_red = R / '.cache/p5-original-universe-producer-observer2-type1/RESULT.json'
assert sha(old_red.read_bytes()) == '0d4890d5966016a4586f62aa23700c05113ff3da6a262256cd6006e1d3dd4e48'
job = {'label': 'ORIGINAL_UNIVERSE_OBSERVER2_FAILED_ONE_STRICT2', 'output_directory': str(D), 'targets': [name], 'context_only_shadows': [], 'shadows': {name: {'before_sha256': '5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b', 'after_sha256': sha(new), 'original_delivery_path': str(new_path), 'short_shadow_path': str(short)}}, 'author_artifacts': {str(freeze_path): sha(freeze_raw), str(review_path): sha(review_raw), str(old_red): sha(old_red.read_bytes())}, 'source_freeze_sha256': sha(freeze_raw), 'physical_base_integration_sha256': '3a1134637fb0a99ad60d697432bd85262944dd2508aa6bf82873d232da9dce59', 'root_delegate_base_path': str(R / '.cache/p5-cold-json-factory-fixtures2-type/ROOT_SRC_DELEGATE_BASE.json'), 'root_delegate_base_sha256': '8818c5000b6218d4c033bb34559cb571e389e302588a32159279ddfb911efdc5', 'runtime': False, 'phase5': 'OPEN'}
job_raw = json.dumps(job, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
with (D / 'JOB.json').open('xb') as file:
    file.write(job_raw)
prepared = {'review_path': str(review_path), 'review_sha256': sha(review_raw), 'job_path': str(D / 'JOB.json'), 'job_sha256': sha(job_raw), 'runner_sha256': sha(runner.read_bytes()), 'head': head, 'tree': tree, 'literal_schema_PASS': True, 'compile_PASS': True, 'type': 'NOT_STARTED', 'runtime': 'UNRUN'}
encoded = json.dumps(prepared, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
with (D / 'PREPARATION.json').open('xb') as file:
    file.write(encoded)
print(json.dumps({**prepared, 'preparation_sha256': sha(encoded)}))
