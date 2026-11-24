from pathlib import Path
import ast
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
WORKER = ROOT / '.cache/p5-workers/system-source-reuse'
HEAD = 'e9bc2c027613fd8de95976f004ea70d20537808b'
BASE = '4ef606b210fd3f49250a8a3bd3e7cd429e1e3049'
EC2 = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'
PATH = 'tests/unit/service/test_native_paper_system_journal.py'
spec = importlib.util.spec_from_file_location('fixture_review_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
def blob(head, path=PATH):
    return g.runner(['git', '-C', str(WORKER), 'show', head + ':' + path]).stdout
def defs(raw):
    return {node.name:node for node in ast.parse(raw).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
def body_bytes(raw, node):
    return b''.join(raw.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
old, new = blob(BASE), blob(HEAD)
old_defs, new_defs = defs(old), defs(new)
helper = '_functional_system_source_error_inputs'
wrapper = 'test_genuine_system_post_full_source_error_accounts_and_retires_original_work'
assert set(new_defs) - set(old_defs) == {helper}
assert set(old_defs) - set(new_defs) == set()
for name, node in old_defs.items():
    if name != wrapper:
        assert body_bytes(old, node) == body_bytes(new, new_defs[name]), name
dump = lambda values:[ast.dump(node, include_attributes=False) for node in values]
a, b = old_defs[wrapper].body, new_defs[wrapper].body
assert len(b) == len(a) + 1 and dump(a) == dump([b[0], *b[2:]])
assert ast.unparse(b[1]) == 'initial_inputs = _functional_system_source_error_inputs(initial_inputs)'
blueprint = defs(blob(EC2, 'tests/unit/store/test_system_incremental_after_own_full.py'))['source_reuse_inputs']
assert dump(new_defs[helper].body[1:]) == dump(blueprint.body[1:])
assert g.git(WORKER, 'diff', '--name-only', EC2, HEAD, '--', 'src', 'tests', 'scripts').splitlines() == [PATH]
manifest = json.loads((ROOT / '.cache/p5-system-source-reuse-20261124/error-functional-inputs-proposal-20261125/manifest.json').read_text())
assert hashlib.sha256(new).hexdigest() == manifest['candidate_sha256']
value = {'head':HEAD, 'base':BASE, 'reviewer':'Root direct small functional-fixture and expected-cleanup review', 'status':'CLOSED0_DIRECT_TEST_FIXTURE_REVIEW_ONLY', 'scope':[PATH], 'findings':[], 'production_source_findings':[], 'independent_product_review_reference':{'head':EC2, 'sha256':'fc2a6b26b24e4d4436f88f79f74161df8ec13b4d27986fca2fb1b743cefaac68'}, 'entire_expected_cleanup_exercise_bytes_held':True, 'every_other_existing_definition_bytes_held':True, 'original_asyncio_run_and_body_ast_held':True, 'functional_helper_body_matches_actual_passed_ec2_fixture':True, 'all_product_and_other_tests_held':True, 'test_sha256':hashlib.sha256(new).hexdigest(), 'assessment':'Expected cleanup calls the actual original admission close exactly once only after all original error-custody assertions pass, requires its exact closed-runtime refusal and completes original scripted-cycle cleanup. A synchronous wrapper prepares actual audited Core history and only registered READ/WRITE functional waits at version+1 before asyncio starts; original helper/body and production acceptance5s6s remain unchanged. Wrong or absent refusal and unrelated body/cleanup errors remain failures. No product/shared helper/private closed-field mutation/new Task/thread.', 'runtime_acceptance':False, 'phase_acceptance':False}
for directory in (ROOT / '.cache/p5-closure-20261123/review', CANON / '.cache/p5-closure-20261123/review'):
    path = directory / 'p5-system-error-fixture-e9bc2c.json'
    assert not path.exists()
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head':HEAD, 'status':value['status'], 'review_sha256':hashlib.sha256(path.read_bytes()).hexdigest(), 'test_sha256':value['test_sha256']}))
