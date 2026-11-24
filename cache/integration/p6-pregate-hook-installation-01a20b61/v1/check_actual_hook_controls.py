"""Text/AST controls for the actual CACHE hook, never product execution."""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
import types

HERE = Path(__file__).resolve().parent
LIVE = Path('C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py')
BEFORE = (HERE / 'pregate-before.py').read_bytes()
SOURCE = LIVE.read_bytes()
TREE = ast.parse(SOURCE)
OLD = ast.parse(BEFORE)
NAMES = {'PROJECTION_HELPER_SHA256', 'TEXT_IO'}
FUNCS = {'load_projection_guard', 'changed_python_lines', 'strict_projection_findings'}
nodes = [n for n in TREE.body if
         isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in NAMES for t in n.targets)
         or isinstance(n, ast.FunctionDef) and n.name in FUNCS]
env = {'__file__': str(LIVE), 'Path': Path, 'hashlib': hashlib,
       'sys': sys, 'types': types, 'ast': ast, 're': re}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(HERE / 'pregate.py'), 'exec'), env)
guard = env['load_projection_guard']()
assert sys.modules[guard.__name__] is guard
RESULTS = []

def check(name, condition):
    assert condition, name
    RESULTS.append({'case': name, 'status': 'PASS'})

sample = '''from trader_domain.venue_models import AlgoRequest
def project(request: AlgoRequest):
    fields = request.model_dump(mode="python")
    return AlgoRequest.model_validate(fields, strict=True)
'''
src = 'src/trader/example.py'
test = 'tests/unit/test_example.py'
all_lines = set(range(1, len(sample.splitlines()) + 1))

def scan(text, *, path=src, lines=all_lines):
    calls = []
    def read(name):
        calls.append(name)
        return text
    findings = env['strict_projection_findings']([path], {path: lines}, read, guard)
    return findings, calls

found, calls = scan(sample)
check('actual-loaded-module-dataclass-and-source-hazard', len(found) == 1 and calls == [src])
found, calls = scan(sample, path=test)
check('actual-hook-checks-changed-test-hazard', len(found) == 1 and calls == [test])
found, calls = scan(sample, lines={1000})
check('unrelated-added-line-keeps-baseline-debt', not found and calls == [src])
found, calls = scan(sample, lines=set())
check('empty-additions-read-no-source', not found and not calls)
found, calls = scan(sample, path='scripts/public_example.py')
check('finite-src-tests-scope-does-not-expand', not found and not calls)
found, calls = scan(sample.replace('request.model_dump(mode="python")', 'dict(request)'))
check('shallow-typed-map-accepted-by-real-helper', not found and calls == [src])
restored = sample.replace('    return AlgoRequest', '    fields["key"] = request.key\n    fields["dispatch_key"] = request.dispatch_key\n    return AlgoRequest')
check('explicit-typed-restoration-accepted', not scan(restored)[0])
wire = sample.replace('AlgoRequest.model_validate(fields, strict=True)', 'AlgoRequest.model_validate_json(request.model_dump_json())')
check('real-json-wire-is-outside-python-projection-rule', not scan(wire)[0])
foreign = sample.replace('from trader_domain.venue_models', 'from external_models')
check('unrelated-class-is-not-broad-dump-ban', not scan(foreign)[0])
found, calls = scan('def broken(:\n', lines={1})
check('parse-failure-becomes-existing-refusal-not-empty-green', len(found) == 1 and 'does not parse' in found[0] and calls == [src])
check('changed-resolved-import-is-a-causal-span', len(scan(sample, lines={1})[0]) == 1)

diff = r'''diff --git a/src/one.py b/src/one.py
--- a/src/one.py
+++ b/src/one.py
@@ -1 +1,3 @@
+first()
+path.read_text()
+last()
@@ -7,2 +9,0 @@
-gone()
-gone()
diff --git "a/tests/a space.py" "b/tests/a space.py"
--- "a/tests/a space.py"
+++ "b/tests/a space.py"
@@ -0,0 +1 @@
+write_text("x")
diff --git "a/tests/\303\251.py" "b/tests/\303\251.py"
--- "a/tests/\303\251.py"
+++ "b/tests/\303\251.py"
@@ -3 +3,2 @@
+call()
+call()
diff --git a/tests/removed.py b/tests/removed.py
--- a/tests/removed.py
+++ /dev/null
@@ -1 +0,0 @@
-old()
diff --git a/tests/renamed.py b/tests/new_name.py
--- a/tests/renamed.py
+++ b/tests/new_name.py
'''
added, io_files = env['changed_python_lines'](diff)
check('multi-hunk-and-delete-only-spans-exact', added['src/one.py'] == {1, 2, 3})
check('quoted-space-destination-keeps-added-guards', added['tests/a space.py'] == {1})
check('git-octal-utf8-destination-keeps-added-guards', added['tests/é.py'] == {3, 4})
check('deleted-path-does-not-create-added-input', '/dev/null' not in added and 'tests/removed.py' not in added)
check('rename-with-no-additions-does-not-renew-debt', added['tests/new_name.py'] == set())
old_main = next(n for n in OLD.body if isinstance(n, ast.FunctionDef) and n.name == '_main_with_oracle')
old_start = next(i for i, n in enumerate(old_main.body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Tuple) and any(isinstance(x, ast.Name) and x.id == 'io_files' for x in t.elts) for t in n.targets))
old_io = old_main.body[old_start:old_start + 2]
old_env = {'py': ['src/one.py'], 'git': lambda *a: diff, 'wt': 'declared-tool-data', 'merge_base': 'old', 'TEXT_IO': env['TEXT_IO']}
exec(compile(ast.Module(body=old_io, type_ignores=[]), 'actual-old-io-ast', 'exec'), old_env)
check('original-io-classification-byte-logic-preserved', io_files == old_env['io_files'] == {'src/one.py'})

main = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == '_main_with_oracle')
diff_calls = [n for n in ast.walk(main) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'git' and any(isinstance(a, ast.Constant) and a.value == '-U0' for a in n.args)]
check('exactly-one-original-global-diff-no-per-file-rescan', len(diff_calls) == 1 and ast.unparse(diff_calls[0]) == "git(wt, 'diff', '-U0', '--no-color', merge_base, 'HEAD', '--', '*.py')")
step8 = next(n for n in main.body if isinstance(n, ast.For) and any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == 'literal_pass_findings' for x in ast.walk(n)))
check('existing-step8-consumes-exact-shared-added-map', 'added = added_lines.get(f, set())' in ast.unparse(step8) and 'git(' not in ast.unparse(step8))
check('source-hook-is-actually-wired-to-main', any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'strict_projection_findings' for n in ast.walk(main)))

blob = next(n for n in main.body if isinstance(n, ast.FunctionDef) and n.name == 'blob')
for clean in (True, False):
    reads = []
    class DataPath:
        def __init__(self, value): self.value = value
        def __truediv__(self, value): return DataPath(str(self.value) + '/' + value)
        def read_bytes(self):
            reads.append(('path', self.value))
            return sample.encode()
    def data_git(*args, binary):
        reads.append(('git', args))
        assert binary is True
        return sample.encode()
    scope = {'clean': clean, 'committed_blobs': {}, 'PROTECTED_NAME': re.compile(r'(?:^|/)bootstrap[^/]*\.toml$'), 'Path': DataPath, 'git': data_git, 'wt': 'declared-workflow-data'}
    exec(compile(ast.Module(body=[blob], type_ignores=[]), 'actual-new-blob-ast', 'exec'), scope)
    assert scope['blob'](src) == scope['blob'](src) == sample.encode()
    check('committed-source-single-fetch-' + ('clean' if clean else 'dirty'), len(reads) == 1)
    scope['committed_blobs']['config/bootstrap.toml'] = b'not-a-permission'
    try:
        scope['blob']('config/bootstrap.toml')
    except RuntimeError:
        pass
    else:
        raise AssertionError('protected name was opened or cache-bypassed')
    check('protected-name-before-cache-' + ('clean' if clean else 'dirty'), len(reads) == 1)

def section5b(tree):
    m = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_main_with_oracle')
    start = next(i for i, n in enumerate(m.body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'current' for t in n.targets))
    return ast.dump(ast.Module(body=m.body[start:start+4], type_ignores=[]), include_attributes=False)

check('entire-existing-five-b-scan-ast-held', section5b(TREE) == section5b(OLD))
unchanged = []
for n in OLD.body:
    if isinstance(n, ast.FunctionDef) and n.name not in {'main', '_main_with_oracle'}:
        candidate = next(x for x in TREE.body if isinstance(x, ast.FunctionDef) and x.name == n.name)
        assert ast.dump(candidate, include_attributes=False) == ast.dump(n, include_attributes=False)
        unchanged.append(n.name)
check('all-other-existing-tool-functions-held', bool(unchanged))
check('actual-installed-tool-matches-reviewed-candidate', LIVE.read_bytes() == SOURCE and hashlib.sha256(SOURCE).hexdigest() == 'ec2cb102b49e831368143205541d6f4eb1e7cb9f0e9287754455fd14f15b9408')
result = {'status': 'ACTUAL_INSTALLED_HOOK_TEXT_AST_CONTROLS_GREEN', 'candidate_sha256': hashlib.sha256(SOURCE).hexdigest(), 'controls': RESULTS, 'count': len(RESULTS), 'unchanged_function_names': unchanged, 'product_imports_tests_or_full_pregate': False, 'actual_installed_tool_byte_bound': True}
out = HERE / 'HOOK-CONTROLS.json'
assert not out.exists()
out.write_bytes((json.dumps(result, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'status': result['status'], 'controls': len(RESULTS), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest()}))
