from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-native-paper-default-factory-r17-v1\default-bootstrap-b3-v1\constructive-birth4-v1\original-universe-producer-observer2-test1-v1')
D = R / '.cache/p5-original-universe-producer-observer2-type1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
runner = R / '_wf/codex-01a187fc/run_current_native_readiness_observer_type1_v14_20261117.py'
assert sha(runner.read_bytes()) == '687f52500a14b6815884d37e641673a2260b48564a3ead65218a003f4fd6e00e'
freeze = E / 'SOURCE_FREEZE.json'
assert sha(freeze.read_bytes()) == 'd3d89c9659032456e18e9edab4d201c7009c0070ab40d8267d4b3b61e38e5ee3'
candidate = E / 'candidate/tests/unit/service/test_default_paper_execution.py'
raw = candidate.read_bytes()
assert sha(raw) == 'b921b308bbfdd5638090be2e6ce073f4e3e847defeb2dab764fae6d779a9a345'
proof = E / 'independent-observer2-review-v1/INDEPENDENT_SCOPE_PROOF.json'
assert sha(proof.read_bytes()) == '8dfa4239f000463aafb94a9b286759faa29ca2a01efb9341c6bf6f228de32565'
review = {
    'reviewer': 'postcommit_controls independent of native_quote_integrated_review author',
    'status': 'CLOSED0_SOURCE_ONLY', 'open_findings': [],
    'freeze_sha256': sha(freeze.read_bytes()), 'candidate_sha256': sha(raw),
    'whole_RAW_AST_inverse_proof': sha(proof.read_bytes()),
    'original_scope': '27 original tests /43 literalcases unchanged after removing only diagnostic imports/class/context and unwrapping one original await',
    'task_thread_correlation': 'NativePaperExecution._hub and _loop set in original constructor. Original MarketSession._run appends child Tasks before entered.set; actual _start awaits Hub.start before the sole wait_until_ready call. Exact session/native Task list then immutable tuple. Bounded pre-wait task references and later PAPER labels use IS only, no hash/result/await/cancel. C current_task called only after same native thread check; missing/foreign captures remain UNATTRIBUTED.',
    'event_data': 'Four retained original producer Codes plus sole wait Code. Bool/enum/finite known exception classes/native ints-or-None only. Exact native error/update kind before args/dict/slot access. Original MarketRestError message inspected solely for two fixed prefix classifications; no arbitrary message/body/header/URL/credentials emitted. Four roles8rows =>32max; explicit seen/overflow/invalid/unattributed.',
    'cleanup': 'Original masks captured before arm. Partial registration tracked; finally restores global/local masks, prior callbacks, checks displacement/masks, frees tool, compares original tool table. Active original exception not replaced by restoration assertions; safe output suppression only after restoration. No alternate Hub/clock/root/HTTP or product authority.',
    'global_event_delivery_note': 'PY_UNWIND is globally delivered alongside globally required EXCEPTION_HANDLED; callbacks immediately restrict to original read_once/update or guard Codes. No extra retained roles/rows. No performance or negligible-overhead claim; actual diagnostic runtime remains unqualified until measured. Not a source blocker within explicit monitoring lease.',
    'qualification': 'Configured author Ruff/format/compile evidence pinned; no reviewer product import/runtime/Mypy/repeatedRuff. Source C0 does not imply typing/runtime/gate or phase acceptance.',
}
review_path = E / 'independent-observer2-review-v1/INDEPENDENT_SOURCE_REVIEW.json'
review_raw = json.dumps(review, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
with review_path.open('xb') as file:
    file.write(review_raw)
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), text=True).strip()
tree = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD^{tree}'], cwd=W, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), text=True).strip()
assert head == '0d1c05ffa8de6e8b18ebd30e021e21b2798d433a' and tree == 'b2bbe9d90df1855a9c8042a9bcae4e67134e3bb0'
assert not D.exists()
(D / 'shadows').mkdir(parents=True)
short = D / 'shadows/observer2.py'
short.write_bytes(raw)
assert short.read_bytes() == candidate.read_bytes()
name = 'tests/unit/service/test_default_paper_execution.py'
job = {'label': 'ORIGINAL_UNIVERSE_PRODUCER_OBSERVER2_FIRST_STRICT1', 'output_directory': str(D), 'targets': [name], 'context_only_shadows': [], 'shadows': {name: {'before_sha256': '5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b', 'after_sha256': sha(raw), 'original_delivery_path': str(candidate), 'short_shadow_path': str(short)}}, 'author_artifacts': {str(freeze): sha(freeze.read_bytes()), str(review_path): sha(review_raw), str(proof): sha(proof.read_bytes())}, 'source_freeze_sha256': sha(freeze.read_bytes()), 'physical_base_integration_sha256': '3a1134637fb0a99ad60d697432bd85262944dd2508aa6bf82873d232da9dce59', 'root_delegate_base_path': str(R / '.cache/p5-cold-json-factory-fixtures2-type/ROOT_SRC_DELEGATE_BASE.json'), 'root_delegate_base_sha256': '8818c5000b6218d4c033bb34559cb571e389e302588a32159279ddfb911efdc5', 'runtime': False, 'phase5': 'OPEN'}
job_raw = json.dumps(job, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
with (D / 'JOB.json').open('xb') as file:
    file.write(job_raw)
module = ast.parse(runner.read_text(encoding='utf-8'))
compile(module, str(runner), 'exec')
for variable, path in [('base_result', R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/native-execution-birth8-factory20-integration-20261117-v1/SOURCE_INTEGRATION.json'), ('base_map', R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/native-execution-birth8-factory20-integration-20261117-v1/STATIC_PHYSICAL2115_AFTER.json')]:
    keys = {n.slice.value for n in ast.walk(module) if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == variable and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str)}
    assert keys <= set(json.loads(path.read_bytes())), (variable, keys)
prepared = {'source_review_path': str(review_path), 'source_review_sha256': sha(review_raw), 'job_path': str(D / 'JOB.json'), 'job_sha256': sha(job_raw), 'runner_path': str(runner), 'runner_sha256': sha(runner.read_bytes()), 'head': head, 'tree': tree, 'literal_schema_audit': 'PASS', 'compile': 'PASS', 'F821': 'PENDING before launch', 'runtime': 'UNRUN', 'type': 'NOT_YET_STARTED'}
encoded = json.dumps(prepared, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
with (D / 'PREPARATION.json').open('xb') as file:
    file.write(encoded)
print(json.dumps({**prepared, 'preparation_sha256': sha(encoded)}))
