"""Native201 exact58 diagnostic preparation; formal pre-gate history remains unqualified. Never execute without separate Root release. A fresh source-only observation and passing bounded oracle are required before materialization."""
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
assert work_name == 'p6-native201-unit58-diagnostic-v3'
assert label == 'DIAG-P6-NATIVE201-UNIT58-V3-A'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native201-unit58-diagnostic-preparation-v3'
ADMISSION = 'DIAGNOSTIC_SOURCE_ONLY_HISTORICAL_PG_UNQUALIFIED'
P = extended_io(R / pg_rel, R / '.cache/p6-full-closure')
S = extended_io(R / selector_rel, R / '.cache/p6-full-closure')
assert P == extended_io(E, R / '.cache/p6-full-closure')
assert S == extended_io(E / 'SELECTORS27.json', R / '.cache/p6-full-closure')
HEAD, TREE, expected_count = 'c1bea7fe0ca5aa20ea282d10a0fd38cf31c4aeb7', '382a90d888fb50d5474c8a5e9b88c1495e32c1f2', 2546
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
checker_path = E / 'source_observation.py'
checker_bytes = checker_path.read_bytes()
CHECKER_SHA = '700c51541ec46712e815b4caf9b51a190d01f7feea2c95f6495742e598031df1'
assert sha(checker_bytes) == CHECKER_SHA
checker_namespace = {'__name__': 'native201_source_observation', '__file__': str(checker_path)}
exec(compile(checker_bytes, str(checker_path), 'exec'), checker_namespace)
source_repository = R / '.claude/worktrees/p6-native-release-facts'
frozen_manifest = (E / 'SOURCE_ONLY_OBSERVATION.json').read_bytes()
assert sha(frozen_manifest) == '9c412c78bdde93aa85c22ffcc1514511ecf120c6039f025746e8d9da34329a2f'
manifest = json.loads(frozen_manifest)
assert manifest['status'] == 'SOURCE_ONLY_OBSERVATION'
assert (manifest['head'], manifest['tree'], manifest['git_metadata_count']) == (HEAD,TREE,expected_count)
# Complete metadata/OID/index fence precedes all tracked source content reads and clone I/O.
source_now = checker_namespace['capture'](source_repository, E)
assert source_now == manifest
oracle = checker_namespace['check'](source_repository,E)
frozen_oracle = (E / 'SOURCE_ORACLE_RESULT.json').read_bytes()
assert sha(frozen_oracle) == '7a26b491b0a3124a4011f05ac3cb903b261bbc096cb205538377b2b959e2c956'
assert oracle == json.loads(frozen_oracle) and not oracle['findings']
assert sha((E / 'SOURCE_DELTA.json').read_bytes()) == 'c66afd0335084880fe341bae6992c1740f5e8f72619bf846aa7f1b90ba57f29d'
assert oracle['status'] == 'SOURCE_ORACLE_PASS_BOUNDED_NOT_PREGATE'
OBSERVATION_SHA = sha(frozen_manifest)
ORACLE_SHA = sha(frozen_oracle)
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

# The new run compares against the fresh current-source manifest, never old PG source.
before = checker_namespace['capture'](F,E,detached=True)
assert {k:v for k,v in before.items() if k != 'branch'} == {k:v for k,v in manifest.items() if k != 'branch'}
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
        assert len(parts) == 1 and False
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
literal_case_count = 0
for selector in selectors:
    filename, function_name = selector.split('::')
    node = next(n for n in seen[filename].body if isinstance(n, ast.FunctionDef) and n.name == function_name)
    cases = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            assert len(decorator.args) >= 2 and isinstance(decorator.args[1], (ast.List, ast.Tuple))
            cases *= len(decorator.args[1].elts)
    literal_case_count += cases
assert literal_case_count == 58
command = [mode, '--leg', leg, '--label', label, '--', *selectors]
assert command[:6] == ['pytest', '--leg', 'A', '--label', 'DIAG-P6-NATIVE201-UNIT58-V3-A', '--']
if literal_parameter_inputs:
    (N / 'LITERAL_PARAMETERS.json').write_text(json.dumps(literal_parameter_inputs, indent=2) + '\n', encoding='utf-8')
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'label': label, 'command': command, 'selectors_literal_AST_validated': True, 'directory_AST_inputs': directory_AST_inputs, 'no_reserved_literal_request': True, 'page_source_pin_preflight': page_preflight, 'source_only_observation_sha256': OBSERVATION_SHA, 'old_pg_is_historical': True, 'wrapper_sha256': WSHA, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'admission': ADMISSION, 'source_identity_current_observation': True, 'new_tool_sha256': TSHA, 'helper_sha256': HSHA, 'source_oracle_receipt_sha256': sha(frozen_oracle), 'protected_physical': before['protected_physical']}, indent=2) + '\n', encoding='utf-8')
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), label, '--diagnostic', *command], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'wrapper_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    print('CURRENT_BOUNDED_DIAGNOSTIC_RUNNING', label, child.pid, flush=True)
    code = child.wait()
after = checker_namespace['capture'](F,E,detached=True)
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = (before == after and sha(T.read_bytes()) == TSHA and sha(H.read_bytes()) == HSHA and sha(W.read_bytes()) == WSHA
         and sha(checker_path.read_bytes()) == CHECKER_SHA
         and sha((E / 'SOURCE_ORACLE_RESULT.json').read_bytes()) == ORACLE_SHA
         and sha((E / 'SOURCE_ONLY_OBSERVATION.json').read_bytes()) == OBSERVATION_SHA)
result = {'head': HEAD, 'label': label, 'exit': code, 'included_RAW_and_all_metadata_before_after_exact': exact, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'admission': ADMISSION, 'formal_pregate_history': 'HOLD', 'source_only_manifest_sha256': OBSERVATION_SHA, 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes()), 'status': 'TERMINAL_OUTER_CHECK_ACTUAL_RECEIPT_AND_SUMMARY'}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
import shutil
artifact = F / '.cache/linux-gate' / label
archive = N / 'actual-results'
assert artifact.is_dir() and not archive.exists()
assert (artifact / 'receipt.json').is_file()
assert any(artifact.rglob('summary.json')), 'missing original terminal summary'
shutil.copytree(artifact, archive)
def archive_inventory(root):
    return {str(p.relative_to(root)).replace('\\','/'): sha(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
assert archive_inventory(artifact) == archive_inventory(archive)
canonical_archive = R / '.cache/linux-gate' / label
assert not canonical_archive.exists()
shutil.copytree(artifact, canonical_archive)
assert archive_inventory(artifact) == archive_inventory(canonical_archive)
(N / 'ARCHIVE_PROOF.json').write_text(json.dumps({'original':str(artifact),'archive':str(archive),'files':archive_inventory(archive),'exact':True},indent=2)+'\n',encoding='utf-8')
print('CURRENT_BOUNDED_DIAGNOSTIC_TERMINAL', json.dumps(result), flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-2500:])
print((N / 'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
