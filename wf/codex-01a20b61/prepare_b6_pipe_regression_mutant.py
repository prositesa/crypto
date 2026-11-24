"""CACHE-only never-merge causal mutant; static source operations, no product import."""
from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-v1'
H = 'e191dd12a31089c465ce56c54016e378a58c9b56'
P = 'tests/unit/deploy/test_brain_spawn_helper.py'
T = 'tests/unit/scaffold/test_linux_gate_brain_composed.py'
N = 'test_partial_worker_pipe_acquisition_retires_the_first_owned_pair'
ORIGINAL = C / '.cache/p7-claude-provider/continuation-20261124/b6-composed-acceptance/source' / P
sha = lambda raw: hashlib.sha256(raw).hexdigest()
blob = lambda raw: hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-C', str(C), *args])
fixed = git('show', H + ':' + P)
prior = ORIGINAL.read_bytes()
oracle = git('show', H + ':' + T)
fixed_tree, prior_tree = ast.parse(fixed), ast.parse(prior)
function = lambda tree: next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_b6_start_worker')
new_def, prior_def = function(fixed_tree), function(prior_tree)
assert sum(isinstance(node, ast.FunctionDef) and node.name == '_b6_start_worker' for node in fixed_tree.body) == 1
def body_span(raw, node):
    lines = raw.splitlines(keepends=True)
    assert node.end_lineno is not None
    return sum(map(len, lines[:node.body[0].lineno - 1])), sum(map(len, lines[:node.end_lineno]))
start, end = body_span(fixed, new_def)
prior_start, prior_end = body_span(prior, prior_def)
old_body = prior[prior_start:prior_end]
fixed_body = fixed[start:end]
assert old_body != fixed_body
old_signature, new_signature = copy.deepcopy(prior_def), copy.deepcopy(new_def)
old_signature.body = new_signature.body = []
assert ast.dump(old_signature) == ast.dump(new_signature)
mutant = fixed[:start] + old_body + fixed[end:]
inverse = mutant[:start] + fixed_body + mutant[start + len(old_body):]
assert inverse == fixed
mutant_tree = ast.parse(mutant)
transformed = copy.deepcopy(fixed_tree)
function(transformed).body = copy.deepcopy(prior_def.body)
assert ast.dump(transformed) == ast.dump(mutant_tree)
assert mutant[:start] == fixed[:start] and mutant[start + len(old_body):] == fixed[end:]
assert [ast.dump(node) for node in function(mutant_tree).body] == [ast.dump(node) for node in prior_def.body]
oracle_tree = ast.parse(oracle)
test = next(node for node in oracle_tree.body if isinstance(node, ast.FunctionDef) and node.name == N)
assert len([node for node in oracle_tree.body if isinstance(node, ast.FunctionDef) and node.name == N]) == 1
text = ast.get_source_segment(oracle.decode(), test)
assert text is not None
assert 'raise OSError(errno.EMFILE, "second worker pipe unavailable")' in text
assert 'assert _descriptor_identity(descriptor) != identity' in text
assert 'if _descriptor_identity(descriptor) == identity:' in text
assert 'os.close(descriptor)' in text
assert 'refuse_fork' in text and 'failed pipe acquisition must not fork' in text
native = git('show', H + ':scripts/linux_si9_root_control.py')
literal = next(node.value for node in ast.parse(native).body if isinstance(node, ast.Assign) and any(isinstance(name, ast.Name) and name.id == 'B6_FIXTURE_SHA256' for name in node.targets))
assert ast.literal_eval(literal) == sha(fixed) == 'a3e4e3c91d3b8215c5f0a1ac91ded90f35477cece1f39fb8068663e55142ada2'
assert sha(mutant) != sha(fixed)
assert not O.exists()
for prefix, raw, path in [('before', fixed, P), ('source', mutant, P), ('before', oracle, T), ('source', oracle, T)]:
    target = O / prefix / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
(O / 'ORIGINAL-PRE-FIX-FUNCTION.py.txt').write_bytes(prior[sum(map(len, prior.splitlines(keepends=True)[:prior_def.lineno - 1])):prior_end])
(O / 'FIXED-FUNCTION.py.txt').write_bytes(fixed[sum(map(len, fixed.splitlines(keepends=True)[:new_def.lineno - 1])):end])
diff = ''.join(difflib.unified_diff(fixed.decode().splitlines(True), mutant.decode().splitlines(True), fromfile='a/' + P, tofile='b/' + P))
patch = ('diff --git a/' + P + ' b/' + P + '\nindex ' + blob(fixed) + '..' + blob(mutant) + ' 100644\n' + diff).encode()
(O / 'B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch').write_bytes(patch)
inverse_diff = ''.join(difflib.unified_diff(mutant.decode().splitlines(True), fixed.decode().splitlines(True), fromfile='a/' + P, tofile='b/' + P))
(O / 'RESTORE_FIXED.full-index.patch').write_bytes(('diff --git a/' + P + ' b/' + P + '\nindex ' + blob(mutant) + '..' + blob(fixed) + ' 100644\n' + inverse_diff).encode())
proof = {'status': 'CACHE_NEVER_MERGE_CAUSAL_FIXTURE_MUTANT_RUNTIME_UNRUN', 'source_head': H, 'source_path': P, 'fixed_sha256': sha(fixed), 'mutant_sha256': sha(mutant), 'fixed_git_blob': blob(fixed), 'mutant_git_blob': blob(mutant), 'original_pre_fix_file': str(ORIGINAL), 'original_pre_fix_file_sha256': sha(prior), 'original_pre_fix_function_body_sha256': sha(old_body), 'fixed_function_body_sha256': sha(fixed_body), 'changed_function_only': '_b6_start_worker', 'changed_body_exactly_original_pre_fix': True, 'entire_module_AST_matches_single_body_replacement': True, 'all_other_source_bytes_outside_function_body_held': True, 'exact_byte_inverse_to_fixed': True, 'selector': T + '::' + N, 'selector_unique_collected_function': True, 'selector_source_sha256': sha(oracle), 'selector_entire_file_byte_held': True, 'selector_test_AST_sha256': sha(ast.dump(test).encode()), 'native_fixture_pin_unmodified': sha(fixed), 'native_eligible': False, 'tracked_branch_or_source_writes': False, 'runtime_Linux_Docker_DIAG_native_SSH_Windows_product_imports_tests': False, 'causal_limit': 'Whole pre-fix worker body only; the single test faults on second pipe before any fork and cannot reach later close-order/primary differences.', 'expected_first_failure': {'type': 'AssertionError', 'path': T, 'line': next(node.lineno for node in ast.walk(test) if isinstance(node, ast.Assert) and ast.unparse(node.test) == '_descriptor_identity(descriptor) != identity'), 'expression': 'assert _descriptor_identity(descriptor) != identity', 'cause': 'First actual own-UID pipe succeeds, second constructor raises EMFILE before pre-fix try; original first two FD identities remain live. Outer test catches expected EMFILE, then detects leaked identity. Its existing finally closes only the same measured own-FD births; listener context owns its socket.', 'not_acceptable_as_biting': 'collection/import/source-pin refusal/Root UID or cap rejection/fork/native gate/deadline failure'}, 'known_fixed_evidence': {'head': H, 'ordinary': '21PASS/3.9s', 'archive_sha256': 'a5ae227256483dae52c245a52b38da890903a9d4cbf647e17abf5565d26dad8f', 'same_review': 'cbaa CLOSED0 Root-delivered'}, 'mutation_acceptance': 'ONE x86 original DIAG selector must fail at the live FD identity assertion; no pin rebind, native run or independent source review; preserve returned21 GREEN without replay.'}
(O / 'SOURCE-GUARD.json').write_bytes((json.dumps(proof, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'path': str(O), 'patch_sha256': sha(patch), 'mutant_sha256': sha(mutant), 'source_guard_sha256': sha((O / 'SOURCE-GUARD.json').read_bytes()), 'expected_failure_line': proof['expected_first_failure']['line']}))
