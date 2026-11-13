"""Root-inspected metadata preparation ONLY. Never invokes/imports a product or workflow."""
import ast
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
E = B / 'after-r2-resolver-v1'
TARGET = R / '_wf/codex-01a187fc/run_anyio_after_r2_resolve_once_20261113.py'
CANDIDATE_SHA = 'f3a0f927e90d1f99096f6cd66a46ef3762cfa02d0c289a194b1bcad88f22cf49'
FREEZE_SHA = '32a077e55480eb4696c55fdc80d48dce44f0e37a03764ec8cdf70605f02cf92e'
PURE_REVIEW_SHA = 'ca28a2fe36cf507cb98c301adcc60fa3ff7c799cc6a771293b3384fafc0bab4d'
CREATED = (
    'ROOT_RESOLVE_BINDING.json', 'ROOT_RESOLVE_ACK.json',
    'ROOT_RESOLVE_CALLER_SOURCE_REVIEW.json',
    'ROOT_RESOLVE_CALLER_SOURCE_REVIEW_DETAILED.json',
)
FORBIDDEN = (
    'ROOT_RESOLVE_RELEASE.json', 'ROOT_FRESH_LOCAL_CENSUS.json',
    'ROOT_FRESH_LOCAL_CENSUS_RAW.json', 'ACTUAL_RESOLVE_INTENT.json',
    'ACTUAL_RESOLVE_RESULT.json', 'ACTUAL_RESOLVE.stdout.bin',
    'ACTUAL_RESOLVE.stderr.bin', 'ACTUAL_RESOLVE.json',
)


def require(ok, label):
    if not ok:
        raise AssertionError(label)


def io(path):
    require(path.is_absolute() and path.is_relative_to(R) and '..' not in path.parts,
            'CANONICAL_PUBLIC_PATH: ' + str(path))
    return Path('\\\\?\\' + str(path))


def digest(value):
    return hashlib.sha256(value).hexdigest()


def pinned(path, expected, expected_length=None):
    value = io(path).read_bytes()
    got = digest(value)
    require(got == expected, 'SHA256: ' + str(path) + ' expected=' + expected + ' actual=' + got)
    if expected_length is not None:
        require(len(value) == expected_length, 'LENGTH: ' + str(path)
                + ' expected=' + str(expected_length) + ' actual=' + str(len(value)))
    return value


def tree(value, name):
    parsed = ast.parse(value.decode('utf-8'), filename=name)
    compile(parsed, name, 'exec')
    return parsed


def ast_equal(left, right, label):
    require(ast.dump(left, include_attributes=False) == ast.dump(right, include_attributes=False),
            'AST: ' + label)


def functions(parsed):
    return {n.name: n for n in parsed.body if isinstance(n, ast.FunctionDef)}


def calls(parsed, owner, name):
    return [n for n in ast.walk(parsed) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
            and n.func.value.id == owner and n.func.attr == name]


def handlers(parsed, marker):
    return [n for n in ast.walk(parsed) if isinstance(n, ast.ExceptHandler)
            and any(isinstance(x, ast.Constant) and x.value == marker for x in ast.walk(n))]


def primary_handlers(parsed):
    result = []
    for n in ast.walk(parsed):
        if not isinstance(n, ast.Try) or not n.finalbody or len(n.handlers) != 1:
            continue
        h = n.handlers[0]
        if any(isinstance(x, ast.Assign) and isinstance(x.value, ast.Name)
               and x.value.id == 'failure'
               and any(isinstance(t, ast.Name) and t.id == 'operation_failure' for t in x.targets)
               for x in h.body):
            result.append(h)
    return result


def rethrows(parsed):
    return [n for n in ast.walk(parsed) if isinstance(n, ast.If)
            and isinstance(n.test, ast.Compare) and isinstance(n.test.left, ast.Name)
            and n.test.left.id == 'operation_failure' and len(n.body) == 1
            and isinstance(n.body[0], ast.Raise)]


def exclusive(path, value):
    with io(path).open('xb') as stream:
        stream.write(value)
    require(io(path).read_bytes() == value, 'EXCLUSIVE_WRITE_READBACK: ' + str(path))
    return digest(value)


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8')


def prepare():
    freeze_raw = pinned(E / 'SOURCE_FREEZE.json', FREEZE_SHA)
    freeze = json.loads(freeze_raw)
    dependencies = freeze['current_dependency_files']
    require(len(dependencies) == 47, 'EXACT_DEPENDENCY_COUNT_47')
    before = {}
    for name, pin in dependencies.items():
        before[name] = pinned(R / name, pin['sha256'], pin['bytes'])
    artifacts = freeze['artifacts']
    for name, pin in artifacts.items():
        pinned(E / name, pin['sha256'], pin['bytes'])
    pure_raw = pinned(E / 'ROOT_PURE_METADATA_REVIEW.json', PURE_REVIEW_SHA)
    pure = json.loads(pure_raw)
    require(pure['status'] == 'ROOT_PURE_METADATA_JOINS_PASS_NO_RESOLUTION_OR_PROBE',
            'ROOT_PURE_METADATA_REVIEW_STATUS')
    require(pure['caller_sha256'] == CANDIDATE_SHA and pure['fixed_count'] == 22
            and pure['actual_assets'] == 10, 'ROOT_PURE_METADATA_22_INPUTS_10_ASSETS')
    candidate = pinned(E / 'run_anyio_after_r2_resolve_once_20261113.py', CANDIDATE_SHA, 25554)
    original = pinned(R / '_wf/codex-01a187fc/run_anyio_original_resolve_once_20261113.py',
                      '26a10dd7d78f3936e0e95926871cea3c0f6870c4a7c17ce556c13052ab0e1cd1')
    r2 = pinned(R / '_wf/codex-01a187fc/run_anyio_original_deploy_r2_once_20261113.py',
                '787734f5b04c0081e9d206552f29384d157991d262b78e5b7d392bee3ec5feb7')
    new_tree = tree(candidate, 'candidate'); old_tree = tree(original, 'original'); r2_tree = tree(r2, 'R2')
    new_functions, old_functions = functions(new_tree), functions(old_tree)
    for name in ('io', 'digest', 'json_bytes'):
        ast_equal(new_functions[name], old_functions[name], 'ORIGINAL_FUNCTION ' + name)
    restored_put = copy.deepcopy(new_functions['put'])
    for node in ast.walk(restored_put):
        if isinstance(node, ast.Name) and node.id == 'E':
            node.id = 'B'
    ast_equal(restored_put, old_functions['put'], 'PUT_ONLY_E_TO_B_INVERSE')
    for owner, name in (('ctx', 'runner'), ('cli', 'make_context'), ('cli', 'held_lock'),
                        ('cli', 'quote_argv'), ('cli', 'ssh_argv'), ('host', 'validate_cleanup_capture')):
        new_calls, old_calls = calls(new_tree, owner, name), calls(old_tree, owner, name)
        require(len(new_calls) == len(old_calls) == 1, 'EXACT_ONE_API_CALL ' + owner + '.' + name)
        ast_equal(new_calls[0], old_calls[0], 'ORIGINAL_API ' + owner + '.' + name)
    for marker in ('capture_failure_type', 'source_pin_failure_type', 'terminal_capture_failure_type'):
        new_handlers, old_handlers = handlers(new_tree, marker), handlers(r2_tree, marker)
        require(len(new_handlers) == len(old_handlers) == 1, 'EXACT_ONE_R2_HANDLER ' + marker)
        ast_equal(new_handlers[0], old_handlers[0], 'R2_HANDLER ' + marker)
    new_primary, old_primary = primary_handlers(new_tree), primary_handlers(r2_tree)
    require(len(new_primary) == len(old_primary) == 1, 'EXACT_ONE_R2_PRIMARY_HANDLER')
    ast_equal(new_primary[0], old_primary[0], 'R2_PRIMARY_OPERATION_HANDLER')
    new_raise, old_raise = rethrows(new_tree), rethrows(r2_tree)
    require(len(new_raise) == len(old_raise) == 1, 'EXACT_ONE_R2_ORIGINAL_RETHROW')
    ast_equal(new_raise[0], old_raise[0], 'R2_ORIGINAL_ERROR_RETHROW')
    values = {}
    for node in new_tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in {'HEAD', 'HOST_SHA', 'ACTION', 'SCOPE', 'FIXED_INPUTS'}:
                values[node.targets[0].id] = ast.literal_eval(node.value)
    require(set(values) == {'HEAD', 'HOST_SHA', 'ACTION', 'SCOPE', 'FIXED_INPUTS'},
            'EXACT_CANDIDATE_METADATA_CONSTANTS')
    require(len(values['FIXED_INPUTS']) == 22 and values['HOST_SHA'] == pure['host_sha256'],
            'CANDIDATE_FIXED22_AND_PURE_HOST')
    for name, expected in values['FIXED_INPUTS'].items():
        require(name in before and digest(before[name]) == expected, 'FIXED_INPUT_IN_47: ' + name)
    require(not io(TARGET).exists(), 'INSTALL_TARGET_MUST_BE_ABSENT')
    require(io(TARGET.parent).is_dir(), 'INSTALL_TARGET_PARENT_MUST_EXIST')
    for name in (*CREATED, *FORBIDDEN):
        require(not io(E / name).exists(), 'FRESH_ABSENT_METADATA_OR_OUTPUT: ' + name)
    require(pinned(E / 'SOURCE_FREEZE.json', FREEZE_SHA) == freeze_raw, 'FREEZE_BEFORE_INSTALL')
    for name, value in before.items():
        require(io(R / name).read_bytes() == value, 'RAW_BEFORE_INSTALL: ' + name)
    # No imported workflow/product code, no generated release/census, no operation.
    hashes = {'installed_caller': exclusive(TARGET, candidate)}
    binding = {
        'format': 'root.anyio-after-r2-resolver-binding.v1',
        'source_head': values['HEAD'], 'action': values['ACTION'], 'scope': values['SCOPE'],
        'driver_sha256': CANDIDATE_SHA, 'host_sha256': values['HOST_SHA'],
        'fixed_input_sha256': values['FIXED_INPUTS'],
    }
    binding_sha = exclusive(E / CREATED[0], json_bytes(binding))
    hashes[CREATED[0]] = binding_sha
    ack = {
        'format': 'root.anyio-native-maintenance-release.v1', 'action': values['ACTION'],
        'source_head': values['HEAD'], 'one_attempt': True, 'host': 'trader@172.31.0.3:22',
        'adapter_sha256': CANDIDATE_SHA, 'binding_sha256': binding_sha,
        'native_window': 'ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP',
    }
    hashes[CREATED[1]] = exclusive(E / CREATED[1], json_bytes(ack))
    compact = {
        'format': 'root.anyio-after-r2-resolver-source-review.v1',
        'status': 'CLOSED0_SOURCE_ONLY', 'source_head': values['HEAD'],
        'driver_sha256': CANDIDATE_SHA, 'host_sha256': values['HOST_SHA'],
        'binding_sha256': binding_sha,
    }
    hashes[CREATED[2]] = exclusive(E / CREATED[2], json_bytes(compact))
    for name, value in before.items():
        require(io(R / name).read_bytes() == value, 'RAW_AFTER_METADATA_WRITES: ' + name)
    detailed = {
        'format': 'root.anyio-after-r2-resolver-source-review-detailed.v1',
        'utc': datetime.now(timezone.utc).isoformat(),
        'status': 'CLOSED_SOURCE_ONLY_FOR_EXACT_BOUND_CALLER_NOT_OPERATIONAL_ACCEPTANCE',
        'caller_sha256': CANDIDATE_SHA, 'source_freeze_sha256': FREEZE_SHA,
        'Root_actual_pure_metadata_review_sha256': PURE_REVIEW_SHA,
        'current47_dependency_hash_and_lengths_before_after_exact': True,
        'candidate_AST_compile_and_original_API_AST_exact': True,
        'R2_all4_failure_handlers_and_original_rethrow_AST_exact': True,
        'io_digest_json_bytes_AST_exact_put_ONLY_E_TO_B_inverse': True,
        'prior_preparer_original_resolver_R2_drivers_and_intents_untouched': True,
        'required_actual_R2_pure_metadata_joins': {'fixed_receipts': 22, 'actual_assets': 10},
        'installed_target': str(TARGET), 'actual_metadata_hashes': dict(hashes),
        'no_release_census_intent_native_ssh_runner_test_or_product_import': True,
        'runner_evidence_boundary': 'Joined full runner IDs are retained DATA only; unchanged original resolve reopens/flocks/fstats actual original IDs before child launch.',
        'next': 'Root fresh actual local process/opaque/native census and exact separate release required before ONE original resolve; .3 exclusive remains held; adoption/HTTP/wholePhase remain OPEN.',
    }
    hashes[CREATED[3]] = exclusive(E / CREATED[3], json_bytes(detailed))
    require(pinned(TARGET, CANDIDATE_SHA, len(candidate)) == candidate, 'FINAL_INSTALLED_BYTES')
    for name, value in before.items():
        require(io(R / name).read_bytes() == value, 'FINAL_RAW_DEPENDENCY: ' + name)
    for name in FORBIDDEN:
        require(not io(E / name).exists(), 'FINAL_FORBIDDEN_MUST_REMAIN_ABSENT: ' + name)
    print(json.dumps({'status': 'METADATA_ONLY_PREPARED_NO_RELEASE_OR_OPERATION',
                      'sha256': hashes, 'dependencies': 47, 'fixed_receipts': 22, 'assets': 10},
                     sort_keys=True), flush=True)


if __name__ == '__main__':
    prepare()
