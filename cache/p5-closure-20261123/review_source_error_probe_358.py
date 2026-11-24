"""Direct review of one small diagnostic delta; product C0 remains independently owned."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
WORKER = ROOT / '.cache/p5-workers/system-source-reuse'
HEAD = '358ce62e87f13cbdf4f9165b9c1783de0f3cdb1a'
BASE = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'
PATH = 'tests/unit/service/test_native_paper_system_journal.py'
spec = importlib.util.spec_from_file_location('probe_checked_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
assert g.git(WORKER, 'diff', '--name-only', BASE, HEAD, '--', 'src', 'tests', 'scripts').splitlines() == [PATH]

def blob(head):
    return g.runner(['git', '-C', str(WORKER), 'show', head + ':' + PATH]).stdout

old, new = blob(BASE), blob(HEAD)
assert hashlib.sha256(new).hexdigest() == '0462679688529f7dbc0c9d3bdbc839251e22b828d23ce5d51508dc8766678c0d'
name = '_exercise_genuine_system_source_error'
def function(raw):
    return next(node for node in ast.parse(raw).body if isinstance(node, ast.AsyncFunctionDef) and node.name == name)
original, observed = function(old), function(new)
old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
assert b''.join(old_lines[:original.lineno-1]) == b''.join(new_lines[:observed.lineno-1])
assert b''.join(old_lines[original.end_lineno:]) == b''.join(new_lines[observed.end_lineno:])
old_with = original.body[0]
assert isinstance(old_with, ast.AsyncWith)
outer = observed.body[4]
assert isinstance(outer, ast.Try)
new_with = outer.body[0]
assert isinstance(new_with, ast.AsyncWith)
inner = new_with.body[0]
assert isinstance(inner, ast.Try)
dump = lambda values: [ast.dump(v, include_attributes=False) for v in values]
assert dump(old_with.items) == dump(new_with.items)
assert dump(old_with.body) == dump(inner.body)
assert sum(isinstance(n, ast.Assert) for n in ast.walk(original)) == sum(isinstance(n, ast.Assert) for n in ast.walk(observed)) == 6
value = {'head':HEAD, 'base':BASE, 'reviewer':'Root direct small test-observer delta review', 'status':'CLOSED0_DIRECT_TEST_OBSERVER_REVIEW_ONLY', 'scope':[PATH + '::_exercise_genuine_system_source_error'], 'findings':[], 'production_source_findings':[], 'independent_product_review_reference':{'head':BASE, 'sha256':'fc2a6b26b24e4d4436f88f79f74161df8ec13b4d27986fca2fb1b743cefaac68'}, 'original_business_body_and_context_ast_held':True, 'all_other_file_bytes_held':True, 'all_product_and_other_tests_held':True, 'original_assertions':6, 'assessment':'Only retains original body exception before shared cleanup and appends bounded scalar custody data after original execution. Ordered exception group preserves both errors when cleanup masks the body. No suppression, success acceptance, new control clock, query, owner mutation, business predicate re-evaluation or production change.', 'runtime_acceptance':False, 'phase_acceptance':False}
for directory in (ROOT / '.cache/p5-closure-20261123/review', CANON / '.cache/p5-closure-20261123/review'):
    target = directory / 'p5-error-control-observer-358ce62.json'
    assert not target.exists()
    target.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head':HEAD, 'status':value['status'], 'review_sha256':hashlib.sha256(target.read_bytes()).hexdigest()}))
