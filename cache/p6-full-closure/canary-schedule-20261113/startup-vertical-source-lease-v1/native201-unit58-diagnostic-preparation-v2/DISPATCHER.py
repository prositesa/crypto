"""Native201 exact58 diagnostic preparation; formal pre-gate history remains unqualified. Never execute without separate Root release. Source oracle RED refuses before materialization."""
from pathlib import Path
import ast
import hashlib
import json
import os
import re
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')

def extended_io(path, root=R / '.cache'):
    raw = str(path)
    if raw.startswith('\\\\?\\'):
        raw = raw[4:]
    normal = Path(raw)
    assert root.is_absolute() and root.is_relative_to(R) and '..' not in root.parts
    assert normal.is_absolute() and normal.is_relative_to(root) and '..' not in normal.parts
    return Path('\\\\?\\' + str(normal)) if sys.platform == 'win32' else normal

assert len(sys.argv) == 7
pg_rel, work_name, label, mode, leg, selector_rel = sys.argv[1:]
assert re.fullmatch('[a-z0-9-]+', work_name)
assert re.fullmatch('[A-Z0-9-]+', label)
assert mode == 'pytest' and leg == 'A'
assert work_name == 'p6-native201-unit58-diagnostic-v2'
assert label == 'DIAG-P6-NATIVE201-UNIT58-V2-A'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native201-unit58-diagnostic-preparation-v2'
ADMISSION = 'DIAGNOSTIC_ONLY_PREGATE_HISTORY_UNQUALIFIED'
P = extended_io(R / pg_rel, R / '.cache/p6-full-closure')
S = extended_io(R / selector_rel, R / '.cache/p6-full-closure')
assert P == extended_io(R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-release-root-control-source3-current-safe-input-pg-v1/current-pg', R / '.cache/p6-full-closure')
assert S == extended_io(E / 'SELECTORS27.json', R / '.cache/p6-full-closure')
pg_bytes = (P / 'RESULT.json').read_bytes()
assert hashlib.sha256(pg_bytes).hexdigest() == '89f373b6473f6cf07e8e0df37deeb442b1bad6ca4411e4f5b9c2dc7503bc2485'
pg = json.loads(pg_bytes)
assert pg['included_RAW_and_all_metadata_before_after_exact']
# Prior PG is reused only as an exact source-identity observation, never current-tool admission.
HEAD, TREE = pg['head'], pg['tree']
expected_count = pg['git_metadata_count']
assert (HEAD, TREE, expected_count) == ('c5028d2cc45e417cda3f160e72505b688f371681', '0ba4f7ef7c76b58504d30d04e0dcc36dfddb6159', 2546)
F = R / '.claude/worktrees' / work_name
N = S.parent / label
T = E / 'tools/pregate.py'
TSHA = '42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9'
H = T.with_name('self_oracle_guard.py')
HSHA = 'd01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda data: hashlib.sha256(data).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert sha(T.read_bytes()) == TSHA and sha(H.read_bytes()) == HSHA and sha(W.read_bytes()) == WSHA
checker_path = E / 'source_oracle_check.py'
checker_bytes = checker_path.read_bytes()
assert sha(checker_bytes) == 'e304f85070299254994af0caa6b3a8213da773cde0d2ea77065f45562fba0f48'
checker_namespace = {'__name__': 'native201_source_oracle_preflight', '__file__': str(checker_path)}
exec(compile(checker_bytes, str(checker_path), 'exec'), checker_namespace)
# This validates complete current metadata before source reads or any clone/label I/O.
oracle = checker_namespace['check'](R, E)
frozen_oracle = (E / 'SOURCE_ORACLE_RESULT.json').read_bytes()
assert sha(frozen_oracle) == 'eeb901f840ca8cd444893db65c82b6eabfe2d934e5d43d023e6c6128d211af53' and oracle == json.loads(frozen_oracle)
assert not oracle['findings'], oracle['findings']
assert oracle['status'] == 'SOURCE_ORACLE_PASS_BOUNDED_NOT_PREGATE'
assert not (R / '.cache/integration/receipts' / (label + '.json')).exists()
assert not (R / '.cache/linux-gate' / label).exists()
assert not F.exists() and not N.exists()
selectors = json.loads(S.read_bytes())
assert sha(S.read_bytes()) == '14d9088241691490127aacc2cd7a2a49e3bce0c935454113224c348e6da90905'
assert isinstance(selectors, list) and len(selectors) == 27 and len(set(selectors)) == 27
assert {item.split('::')[0] for item in selectors} == set(checker_namespace['NAMED'])
N.mkdir()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, env=env, check=True, stdout=subprocess.DEVNULL)

page_preflight = None
page_importers = {'tests/unit/service/test_native_paper_market_refresh.py', 'tests/unit/service/test_native_paper_order_records.py', 'tests/unit/service/test_native_paper_primary_observed.py', 'tests/unit/service/test_native_paper_operating_recovery.py'}
if any(selector.split('::')[0] in page_importers for selector in selectors):
    page_guard = R / '_wf/codex-01a187fc/page_source_pin_preflight.py'
    page_namespace = {'__name__': '_root_frozen_page_preflight'}
    exec(compile(page_guard.read_text(encoding='utf-8'), str(page_guard), 'exec'), page_namespace)
    page_preflight = page_namespace['validate_page_pins'](F)
    page_preflight['guard_sha256'] = sha(page_guard.read_bytes())

# Reuse the exact already-qualified public RAW/index capture; no protected file access.
capture_path = E / 'tools/capture_source.py'
CAPTURE_SHA = '14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267'
capture_source_bytes = capture_path.read_bytes()
assert sha(capture_source_bytes) == CAPTURE_SHA
source = ast.parse(capture_source_bytes.decode('utf-8'))
functions = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(functions) == 2
import stat
namespace = dict(globals())
exec(compile(ast.Module(body=functions, type_ignores=[]), '<same-current-public-source-capture>', 'exec'), namespace)
capture = namespace['capture']
assert sha(capture_path.read_bytes()) == CAPTURE_SHA
before = capture()
assert sha(capture_path.read_bytes()) == CAPTURE_SHA
saved_after_bytes = (P / 'AFTER.json').read_bytes()
assert sha(saved_after_bytes) == pg['after_sha256']
saved_source = json.loads(saved_after_bytes)
assert saved_source['pregate_sha256'] == '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert {key: value for key, value in before.items() if key != 'pregate_sha256'} == {key: value for key, value in saved_source.items() if key != 'pregate_sha256'}
assert before['pregate_sha256'] == TSHA
# Old-tool and new-tool pins are deliberately separate; no old receipt is retagged.
seen = {}
directory_AST_inputs = {}
literal_parameter_inputs = {}
for selector in selectors:
    assert isinstance(selector, str) and not selector.startswith('-')
    parts = selector.split('::')
    name = parts[0]
    selected_parameter = None
    if '[' in parts[-1]:
        parameter = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\[(schedule)\]', parts[-1])
        assert parameter is not None and len(parts) == 2
        assert name == 'tests/unit/risk/test_market_source_quality_copy.py'
        assert parameter.group(1) == 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'
        parts[-1], selected_parameter = parameter.group(1), parameter.group(2)
    assert name.startswith('tests/') and '..' not in name.split('/')
    assert name != PROTECTED
    if not name.endswith('.py'):
        assert len(parts) == 1 and name in pg['actual_affected_paths']
        literal_inputs = sorted(path for path in before['files'] if path.startswith(name.rstrip('/') + '/') and path.endswith('.py'))
        assert literal_inputs
        directory_AST_inputs[name] = literal_inputs
        for literal_input in literal_inputs:
            seen.setdefault(literal_input, ast.parse((F / literal_input).read_text(encoding='utf-8')))
        continue
    tree = seen.setdefault(name, ast.parse((F / name).read_text(encoding='utf-8')))
    node = tree
    for literal in parts[1:]:
        assert re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', literal)
        matches = [item for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and item.name == literal]
        assert len(matches) == 1, selector
        node = matches[0]
    if selected_parameter is not None:
        assert isinstance(node, ast.FunctionDef)
        decorators = [item for item in node.decorator_list if isinstance(item, ast.Call)
                      and isinstance(item.func, ast.Attribute) and item.func.attr == 'parametrize']
        assert len(decorators) == 1 and not decorators[0].keywords
        args = decorators[0].args
        assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'row'
        assert ast.literal_eval(args[1]) == ['instrument', 'schedule']
        literal_parameter_inputs[selector] = {'parameter': 'row', 'literal_values': ['instrument', 'schedule'], 'selected_id': selected_parameter}
for tree in seen.values():
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize' and call.args:
            arg = call.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert 'request' not in {item.strip() for item in arg.value.split(',')}
            elif isinstance(arg, (ast.List, ast.Tuple)):
                assert all(not (isinstance(item, ast.Constant) and item.value == 'request') for item in arg.elts)

assert not directory_AST_inputs and not literal_parameter_inputs
command = [mode, '--leg', leg, '--label', label, '--', *selectors]
assert command[:6] == ['pytest', '--leg', 'A', '--label', 'DIAG-P6-NATIVE201-UNIT58-V2-A', '--']
if literal_parameter_inputs:
    (N / 'LITERAL_PARAMETERS.json').write_text(json.dumps(literal_parameter_inputs, indent=2) + '\n', encoding='utf-8')
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'label': label, 'command': command, 'selectors_literal_AST_validated': True, 'directory_AST_inputs': directory_AST_inputs, 'no_reserved_literal_request': True, 'page_source_pin_preflight': page_preflight, 'pregate_result_sha256': sha((P / 'RESULT.json').read_bytes()), 'wrapper_sha256': WSHA, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'admission': ADMISSION, 'source_identity_only_previous_pg': True, 'new_tool_sha256': TSHA, 'helper_sha256': HSHA, 'source_oracle_receipt_sha256': sha(frozen_oracle), 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), label, '--diagnostic', *command], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'wrapper_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    print('CURRENT_BOUNDED_DIAGNOSTIC_RUNNING', label, child.pid, flush=True)
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = (before == after and sha(T.read_bytes()) == TSHA and sha(H.read_bytes()) == HSHA and sha(W.read_bytes()) == WSHA
         and sha(checker_path.read_bytes()) == 'e304f85070299254994af0caa6b3a8213da773cde0d2ea77065f45562fba0f48'
         and sha((E / 'SOURCE_ORACLE_RESULT.json').read_bytes()) == 'eeb901f840ca8cd444893db65c82b6eabfe2d934e5d43d023e6c6128d211af53'
         and sha(capture_path.read_bytes()) == CAPTURE_SHA
         and sha((P / 'AFTER.json').read_bytes()) == pg['after_sha256'])
result = {'head': HEAD, 'label': label, 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': exact, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'admission': ADMISSION, 'formal_pregate_history': 'HOLD', 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes()), 'status': 'TERMINAL_OUTER_CHECK_ACTUAL_RECEIPT_AND_SUMMARY'}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_BOUNDED_DIAGNOSTIC_TERMINAL', json.dumps(result), flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-2500:])
print((N / 'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
