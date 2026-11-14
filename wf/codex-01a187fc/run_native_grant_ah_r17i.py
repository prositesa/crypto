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
assert mode == 'pytest' and leg == 'A'
P = extended_io(R / pg_rel, R / '.cache/p6-full-closure')
S = extended_io(R / selector_rel, R / '.cache/p6-full-closure')
pg_bytes = (P / 'RESULT.json').read_bytes()
assert hashlib.sha256(pg_bytes).hexdigest() == '1185fb7ee0da7d23f5b20b640ce69bc3b6005c317e5ac83caf39cc7544b18b7e'
pg = json.loads(pg_bytes)
assert pg['pregate_process_exit'] == 0 and pg['exit'] == 1
assert pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['required_affected_obligations'] == ['tests/architecture', 'tests/hardening']
assert pg['required_affected_obligations_present'] is False
assert len(pg['actual_affected_paths']) == 36
assert 'tests/architecture' in pg['actual_affected_paths'] and 'tests/hardening' not in pg['actual_affected_paths']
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
assert HEAD == 'cdae8ce6922270d5574cba0fad74aa0abee2676d' and TREE == '72d4eccb6f620494efead9e8d653fcf81939762c' and expected_count == 2591
assert label == 'DIAG-NATIVE-GRANT-AH-R17I-A' and work_name == 'p5-native-grant-ah-r17i-a'
assert pg_rel == '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/current-native-quote9-pfs1-delta-pregate-r17-5' and selector_rel == '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/NATIVE_GRANT_AH_R17H_SELECTORS.json'
assert pg['tool_sha256'] == TSHA and pg['scope'] == 'PUBLIC_SOURCE_SAFE_DELTA_STATIC_DIAGNOSTIC_NOT_WHOLE_GATE'
# Original static process GREEN, wrapper remains RED for missing hardening.
# Execute BOTH mandatory directories explicitly; never relabel autodetected36.
assert pg['required_affected_obligations_present'] is False
assert sha(S.read_bytes()) == 'e6e5e15157fea6ec2eec6d93f54080ab1b40ce1b5f89089bd0b2db51fd6425c4'
assert not F.exists() and not N.exists()
selectors = json.loads(S.read_bytes())
assert selectors == ['tests/architecture', 'tests/hardening'] and len(set(selectors)) == 2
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
assert before['files']['src/trader/risk/native_paper.py']['sha256'] == '3932aef6be930cbd9145cbe513a50054a66a768830bcbc70d37b9ce32592cecb'
assert before['files']['tests/unit/risk/test_native_paper_prepared_entry.py']['sha256'] == 'adbedbf715859da3de83bd9c6f52742ee423f1c5f1ed499ee65c086f7a93a561'
seen = {}
directory_AST_inputs = {}
literal_parameter_inputs = {}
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
        assert len(parts) == 1 and name in {'tests/architecture', 'tests/hardening'} and name in selectors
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
    assert isinstance(node, ast.FunctionDef)
    decorators = [item for item in node.decorator_list if isinstance(item, ast.Call)
                  and isinstance(item.func, ast.Attribute) and item.func.attr == 'parametrize']
    if selected_parameter is None:
        assert not decorators, 'Bare function would expand unselected parameter cases'
    else:
        assert len(decorators) == len(node.decorator_list) == 1
        decorator = decorators[0]
        parameter_call = decorator.func
        assert isinstance(parameter_call.value, ast.Attribute) and parameter_call.value.attr == 'mark'
        assert isinstance(parameter_call.value.value, ast.Name) and parameter_call.value.value.id == 'pytest'
        assert len(decorator.args) == 2 and isinstance(decorator.args[0], ast.Constant)
        parameter_name = decorator.args[0].value
        assert isinstance(parameter_name, str) and parameter_name != 'request' and ',' not in parameter_name
        values = ast.literal_eval(decorator.args[1])
        assert type(values) is list and values and all(type(value) in (str, bool) for value in values)
        assert all(keyword.arg == 'ids' for keyword in decorator.keywords) and len(decorator.keywords) <= 1
        if decorator.keywords:
            ids = ast.literal_eval(decorator.keywords[0].value)
            assert type(ids) is list and len(ids) == len(values) and all(type(value) is str for value in ids)
        else:
            assert all(type(value) is str for value in values)
            ids = values
        assert len(set(ids)) == len(ids) and selected_parameter in ids
        literal_parameter_inputs[selector] = {'parameter': parameter_name, 'literal_values': values,
                                             'literal_ids': ids, 'selected_id': selected_parameter}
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
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'label': label, 'command': command, 'selectors_literal_AST_validated': True, 'directory_AST_inputs': directory_AST_inputs, 'no_reserved_literal_request': True, 'page_source_pin_preflight': page_preflight, 'pregate_result_sha256': sha((P / 'RESULT.json').read_bytes()), 'pregate_tool_sha256': TSHA, 'pregate_tool_path': str(T), 'pregate_tool_kind': 'PUBLIC_SOURCE_SAFE_REVISION_FROM3DA9', 'original_pregate_tool_sha256': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7', 'selector_packet_sha256': 'e6e5e15157fea6ec2eec6d93f54080ab1b40ce1b5f89089bd0b2db51fd6425c4', 'required_architecture_status': 'MANDATORY_ARCHITECTURE_AND_HARDENING_EXPLICIT_DIRECTORY_SCOPE', 'wrapper_sha256': WSHA, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), label, '--diagnostic', *command], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'wrapper_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    print('CURRENT_BOUNDED_DIAGNOSTIC_RUNNING', label, child.pid, flush=True)
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = (before == after and sha(T.read_bytes()) == TSHA and sha(W.read_bytes()) == WSHA
         and sha(capture_path.read_bytes()) == CAPTURE_SHA
         and sha((P / 'AFTER.json').read_bytes()) == pg['after_sha256']
         and sha((P / 'RESULT.json').read_bytes()) == '1185fb7ee0da7d23f5b20b640ce69bc3b6005c317e5ac83caf39cc7544b18b7e')
result = {'head': HEAD, 'label': label, 'pregate_tool_sha256': TSHA, 'pregate_tool_path': str(T), 'pregate_tool_kind': 'PUBLIC_SOURCE_SAFE_REVISION_FROM3DA9', 'original_pregate_tool_sha256': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7', 'selector_packet_sha256': 'e6e5e15157fea6ec2eec6d93f54080ab1b40ce1b5f89089bd0b2db51fd6425c4', 'required_architecture_status': 'MANDATORY_ARCHITECTURE_AND_HARDENING_EXPLICIT_DIRECTORY_SCOPE', 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': exact, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes()), 'status': 'TERMINAL_OUTER_CHECK_ACTUAL_RECEIPT_AND_SUMMARY'}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_BOUNDED_DIAGNOSTIC_TERMINAL', json.dumps(result), flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-2500:])
print((N / 'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
