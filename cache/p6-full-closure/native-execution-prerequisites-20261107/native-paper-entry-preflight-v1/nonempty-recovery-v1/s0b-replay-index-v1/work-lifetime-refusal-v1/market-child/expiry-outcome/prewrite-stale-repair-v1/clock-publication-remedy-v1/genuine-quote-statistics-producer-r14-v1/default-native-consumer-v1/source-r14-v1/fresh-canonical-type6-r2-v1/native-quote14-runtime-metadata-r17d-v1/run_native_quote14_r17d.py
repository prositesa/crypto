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
EXPECTED_PG_RESULT_SHA = 'PENDING_ROOT_ACTUAL_GREEN_RESULT'
assert re.fullmatch('[0-9a-f]{64}', EXPECTED_PG_RESULT_SHA), 'Root actual GREEN PG SHA must replace pending metadata before any workflow action'
pg_bytes = (P / 'RESULT.json').read_bytes()
assert hashlib.sha256(pg_bytes).hexdigest() == EXPECTED_PG_RESULT_SHA
pg = json.loads(pg_bytes)
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
HEAD, TREE = pg['head'], pg['tree']
expected_count = pg['git_metadata_count']
F = R / '.claude/worktrees' / work_name
N = S.parent / label
T = R / '_wf/codex-01a187fc/pregate_public_source_safe_r3_candidate_20261114.py'
TSHA = '8c6ff00bde9f8059eaf5806725433d9d02d1cf862634bf95fce0b58686f111bc'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda data: hashlib.sha256(data).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert sha(T.read_bytes()) == TSHA and sha(W.read_bytes()) == WSHA
assert HEAD == 'e1cf1e59cca22da21855268cb1b15d96f856b988' and TREE == '44a9d7703895581318b5f96e930d3e86932a7bb5' and expected_count == 2591
assert label == 'DIAG-NATIVE-QUOTE14-R17D-A' and work_name == 'p5-native-quote14-r17d-a'
assert pg_rel == '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/current-native-quote6-fix4-delta-pregate-r17-3' and selector_rel == '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/NATIVE_QUOTE14_R17D_SELECTORS.json'
assert pg['tool_sha256'] == TSHA and pg['scope'] == 'PUBLIC_SOURCE_SAFE_DELTA_STATIC_DIAGNOSTIC_NOT_WHOLE_GATE'
assert pg['required_affected_obligations_present'] and all(name in pg['actual_affected_paths'] for name in ('tests/architecture', 'tests/hardening'))
assert sha(S.read_bytes()) == 'ac9dc4724441f172e7a82549d83e70087769733df7f4d4be19d7bcb8c088494b'
assert not F.exists() and not N.exists()
selectors = json.loads(S.read_bytes())
assert isinstance(selectors, list) and len(selectors) == len(set(selectors)) == 12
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
capture_path = R / '_wf/codex-01a187fc/run_primary_current_source_pregate_2591_20261114.py'
CAPTURE_SHA = '49f43de3d8eb10a51a079c94ae630c1b53562ab9531e783a304191b373837d57'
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
assert before['files']['src/trader/risk/engine.py']['sha256'] == 'afa52b13059dd8652072616dbcf4117d758a7ab3a3202b0f22f1ad437eb06da3'
assert before['files']['src/trader/risk/native_paper.py']['sha256'] == '4b1a45426825c84e5daa1d355edd7602d221e7d54552957f217aca53fc6f160c'
assert before['files']['tests/unit/service/test_runtime_inputs.py']['sha256'] == 'cba8821069886c2e2f2c0d32d256f864523c3d9d6b9d0519fefe3a5655b0f366'
assert before['files']['tests/unit/service/test_native_paper_service.py']['sha256'] == '16559b25d90359c48031b1f095b283a23ccfc95ea9bc75d1390d05719c2d1ecb'
seen = {}
directory_AST_inputs = {}
literal_parameter_inputs = {}
planned_literal_cases = 0
for selector in selectors:
    assert isinstance(selector, str) and not selector.startswith('-')
    parts = selector.split('::')
    name = parts[0]
    selected_parameter = None
    if '[' in parts[-1]:
        parameter = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\[([A-Za-z_][A-Za-z0-9_-]*)\]', parts[-1])
        assert parameter is not None and len(parts) == 2
        assert name == 'tests/unit/risk/test_native_paper_prepared_entry.py'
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
    assert isinstance(node, ast.FunctionDef) and selected_parameter is None
    decorators = [item for item in node.decorator_list if isinstance(item, ast.Call)
                  and isinstance(item.func, ast.Attribute) and item.func.attr == 'parametrize']
    if decorators:
        assert selector == 'tests/unit/service/test_runtime_inputs.py::test_native_cache_authenticates_view_origin_before_getter_or_method_donor'
        assert len(decorators) == len(node.decorator_list) == 1
        decorator = decorators[0]
        assert ast.unparse(decorator.func) == 'pytest.mark.parametrize'
        assert len(decorator.args) == 2 and not decorator.keywords
        names = ast.literal_eval(decorator.args[0])
        values = ast.literal_eval(decorator.args[1])
        assert names == ('slot', 'refusal') and 'request' not in names
        assert values == [('view', 'PAPER_HUB_ORIGINAL_READS_REQUIRED'),
                          ('symbol', 'PAPER_READ_DEFINING_ORIGIN_REQUIRED'),
                          ('verdict', 'PAPER_READ_DEFINING_ORIGIN_REQUIRED')]
        literal_parameter_inputs[selector] = {'parameters': names, 'literal_values': values,
                                             'planned_literal_cases': len(values),
                                             'selection': 'ALL_DECLARED_LITERAL_ROWS_ONLY_NO_GENERATED_ID_GUESS'}
        planned_literal_cases += len(values)
    else:
        planned_literal_cases += 1
assert planned_literal_cases == 14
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
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'label': label, 'command': command, 'selectors_literal_AST_validated': True, 'directory_AST_inputs': directory_AST_inputs, 'no_reserved_literal_request': True, 'page_source_pin_preflight': page_preflight, 'pregate_result_sha256': sha((P / 'RESULT.json').read_bytes()), 'pregate_tool_sha256': TSHA, 'pregate_tool_path': str(T), 'pregate_tool_kind': 'PUBLIC_SOURCE_SAFE_REVISION_FROM3DA9', 'original_pregate_tool_sha256': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7', 'selector_packet_sha256': 'ac9dc4724441f172e7a82549d83e70087769733df7f4d4be19d7bcb8c088494b', 'required_architecture_status': 'REQUIRED_SEPARATE_BEFORE_FULL_GATE_NOT_EXECUTED_BY_THIS_BOUNDED_PACKET', 'wrapper_sha256': WSHA, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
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
result = {'head': HEAD, 'label': label, 'pregate_tool_sha256': TSHA, 'pregate_tool_path': str(T), 'pregate_tool_kind': 'PUBLIC_SOURCE_SAFE_REVISION_FROM3DA9', 'original_pregate_tool_sha256': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7', 'selector_packet_sha256': 'ac9dc4724441f172e7a82549d83e70087769733df7f4d4be19d7bcb8c088494b', 'required_architecture_status': 'REQUIRED_SEPARATE_BEFORE_FULL_GATE_NOT_EXECUTED_BY_THIS_BOUNDED_PACKET', 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': exact, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes()), 'status': 'TERMINAL_OUTER_CHECK_ACTUAL_RECEIPT_AND_SUMMARY'}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_BOUNDED_DIAGNOSTIC_TERMINAL', json.dumps(result), flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-2500:])
print((N / 'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
