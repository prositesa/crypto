"""Root bounded measurement through the unchanged shared receipt tool."""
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
assert mode in {'pytest', 'router-pytest'} and leg in {'A', 'B'}
P = extended_io(R / pg_rel, R / '.cache/p6-full-closure')
S = extended_io(R / selector_rel, R / '.cache/p6-full-closure')
pg = json.loads((P / 'RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
HEAD, TREE = pg['head'], pg['tree']
expected_count = pg['git_metadata_count']
F = R / '.claude/worktrees' / work_name
N = S.parent / label
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda data: hashlib.sha256(data).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert sha(T.read_bytes()) == TSHA and sha(W.read_bytes()) == WSHA
assert not F.exists() and not N.exists()
selectors = json.loads(S.read_bytes())
assert isinstance(selectors, list) and selectors and len(set(selectors)) == len(selectors)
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
capture_path = R / '_wf/codex-01a187fc/run_primary_current_source_pregate_2584_20261113.py'
CAPTURE_SHA = 'cf392f219dc57ec3591b8093fd7973cfc4c6de2944cb7a882da14e153608f25e'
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
assert before == json.loads(saved_after_bytes)
seen = {}
directory_AST_inputs = {}
literal_parameter_inputs = {}
for selector in selectors:
    assert isinstance(selector, str) and not selector.startswith('-')
    parts = selector.split('::')
    name = parts[0]
    selected_parameter = None
    if '[' in parts[-1]:
        if parts[-1] == 'test_run_row_is_killed_in_the_call_phase[NEW-E15-CF-02]':
            assert len(parts) == 2 and name == 'tests/hardening/h5/test_mutation_round.py'
            parts[-1], selected_parameter = 'test_run_row_is_killed_in_the_call_phase', 'NEW-E15-CF-02'
        else:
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
    if selected_parameter == 'NEW-E15-CF-02':
        assert isinstance(node, ast.FunctionDef)
        expected_decorator = ast.parse('pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.RUN), ids=_row_id)', mode='eval').body
        assert len(node.decorator_list) == 1
        assert ast.dump(node.decorator_list[0], include_attributes=False) == ast.dump(expected_decorator, include_attributes=False)
        catalogue_name = 'tests/hardening/h5/rows/exec.json'
        catalogue_raw = (F / catalogue_name).read_bytes()
        assert sha(catalogue_raw) == before['files'][catalogue_name]['sha256']
        matches = [row for row in json.loads(catalogue_raw) if row.get('id') == selected_parameter]
        assert len(matches) == 1
        row = matches[0]
        assert row['kind'] == 'RUN' and row['module'] == 'trader.adapters.paper.venue'
        assert row['killing'] == ['tests/unit/paper/test_venue.py::test_live_envelope_or_live_scope_never_reaches_the_paper_core']
        target_name = 'src/trader/adapters/paper/venue.py'
        target_raw = (F / target_name).read_bytes()
        assert sha(target_raw) == before['files'][target_name]['sha256']
        target_source = target_raw.decode('utf-8')
        assert target_source.count(row['anchor']) == 1 and row['anchor'] != row['replacement']
        compile(target_source.replace(row['anchor'], row['replacement'], 1), '<source-only-original-CF02-payload-preflight>', 'exec')
        literal_parameter_inputs[selector] = {'parameter': 'row', 'selected_id': selected_parameter, 'catalogue_sha256': sha(catalogue_raw), 'source_sha256': sha(target_raw), 'row': row, 'decorator_AST_exact': True}
    elif selected_parameter is not None:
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

command = [mode, '--leg', leg, '--label', label, '--', *selectors]
if literal_parameter_inputs:
    (N / 'LITERAL_PARAMETERS.json').write_text(json.dumps(literal_parameter_inputs, indent=2) + '\n', encoding='utf-8')
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'label': label, 'command': command, 'selectors_literal_AST_validated': True, 'directory_AST_inputs': directory_AST_inputs, 'no_reserved_literal_request': True, 'page_source_pin_preflight': page_preflight, 'pregate_result_sha256': sha((P / 'RESULT.json').read_bytes()), 'wrapper_sha256': WSHA, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), label, '--diagnostic', *command], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'wrapper_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    print('CURRENT_BOUNDED_DIAGNOSTIC_RUNNING', label, child.pid, flush=True)
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = (before == after and sha(T.read_bytes()) == TSHA and sha(W.read_bytes()) == WSHA
         and sha(capture_path.read_bytes()) == CAPTURE_SHA
         and sha((P / 'AFTER.json').read_bytes()) == pg['after_sha256'])
result = {'head': HEAD, 'label': label, 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': exact, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes()), 'status': 'TERMINAL_OUTER_CHECK_ACTUAL_RECEIPT_AND_SUMMARY'}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_BOUNDED_DIAGNOSTIC_TERMINAL', json.dumps(result), flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-2500:])
print((N / 'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
