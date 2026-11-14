"""Read-only source diagnosis of the two actual archived original NORMAL66 failures."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
F = R / '.claude/worktrees/p6-http-final-normal66-a'
Q = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = Q / 'normal66-final-doccarrier-v1'
O = E / 'leg-a-v1'
N = O / 'PRE-P6-PORTAL-HTTP66-A'
D = E / 'actual2-source-diagnosis-v1'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
assert not D.exists()
actualraw = (N / 'ROOT_ACTUAL_RESULT.json').read_bytes()
assert SHA(actualraw) == 'f8c61256a8fe2e4430b5cb86ed970f24b54ec51957b2b2ce95183fe9b08692c4'
actual = json.loads(actualraw)
assert actual['outcomes'] == {'failed': 2, 'passed': 12608} and actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert actual['head'] == 'eac16910fcc11937737b91b04b05c3be77bc7161' and actual['included_RAW_and_all_metadata_before_after_exact']
pf = json.loads((O / 'PREFLIGHT.json').read_bytes())
names = ['src/trader_dash/__init__.py', 'src/trader_dash/app.py', 'src/trader_dash/security.py',
         'tests/architecture/test_tripwires.py', 'tests/architecture/rules/scope_portal.py', 'tests/architecture/rules/hygiene.py']
capture = json.loads((N / 'AFTER.json').read_bytes())
pins = {name: SHA((F / name).read_bytes()) for name in names}
assert all(pins[name] == capture['files'][name]['sha256'] == SHA((W / name).read_bytes()) for name in names)
scope = ast.parse((F / names[4]).read_text(encoding='utf-8'))
decls = [node for node in scope.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'EARLY_PORTAL_PLANS' for t in node.targets)]
assert len(decls) == 1
plans = ast.literal_eval(decls[0].value)
assert plans == ('.cache/linux-design/PLAN.md', '.cache/brain-design/PLAN.md')
init_text = (F / names[0]).read_text(encoding='utf-8')
missing = [plan for plan in plans if plan not in init_text]
assert missing == list(plans)
app = ast.parse((F / names[1]).read_text(encoding='utf-8'))
bare = [node for node in app.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name) and node.value.func.id == 'http_source_declarations']
assert len(bare) == 1 and bare[0].lineno == 422
trips = ast.parse((F / names[3]).read_text(encoding='utf-8'))
failed_ids = [row['id'] for row in actual['failures']]
assert failed_ids == [
    'tests/architecture/test_tripwires.py::test_the_early_portal_opens_only_its_own_package_and_names_both_plans',
    'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src']
for nodeid in failed_ids:
    assert len([node for node in trips.body if isinstance(node, ast.FunctionDef) and node.name == nodeid.split('::')[1]]) == 1
record = json.loads((E / 'leg-a-terminal-commit-v1/RESULT.json').read_bytes())
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip() == record['head']
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain=v1', '-z', '--', '.', ':(exclude)deploy/router/bootstrap.toml'], cwd=W, env=env)
D.mkdir()
for name in names:
    target = D / 'SOURCE' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((F / name).read_bytes())
diagnosis = {'status': 'ACTUAL2_SOURCE_CAUSES_CONFIRMED_READ_ONLY_NO_SOURCE_OR_TEST_ACTION',
             'source_head': actual['head'], 'source_tree': actual['tree'], 'count': 2542,
             'actual_ROOT_sha256': SHA(actualraw), 'raw_sha256': actual['actual_artifacts']['pytest-A.log']['sha256'],
             'actual_outcomes': actual['outcomes'], 'actual_failed_ids': failed_ids,
             'all2542_before_after_exact': True, 'source_pins_before_after': pins,
             'cause1': {'test_line': 1274, 'owner_path': names[0], 'declaring_rule': names[4] + ':11',
                        'confirmed': 'The rewritten package docstring contains neither original required plan path; the unchanged both-plan assertion fails.', 'missing_exact_plan_literals': missing},
             'cause2': {'test_line': 1300, 'owner_path': names[1], 'source_line': 422,
                        'original_scanner': names[5] + ':166-168',
                        'confirmed': 'A bare module-level Expr calls http_source_declarations() at import. Original HYG-1 flags nonconstant module Expr, matching the actual exact app.py:422 report.',
                        'helper_definition': names[2] + ':558',
                        'semantics_to_preserve': 'Real finite metadata/body/delegate/json/header provenance checks and retained original safe error operands; constructors/read/admission checks must remain strict. No fake assignment wrapper or generic import/scanner waiver.'},
             'minimum_candidate_owner_paths': names[:2], 'supporting_dependencies_read_only_not_automatic_edit_scope': names[2:],
             'test_oracles_and_scanner_grants_must_not_be_weakened': True,
             'HF_terminal_commit_pushed_remote_verified_clean': record['head'],
             'B_state': 'STOP_NOT_LAUNCHED', 'no_passing12608_or_oldhealthy1_73_replay': True,
             'next': 'Root claims finite existing HTTP7 repair before source edit; same owner preserves safe operand/provenance and original architecture oracles, source-only review/static, then Root decides exact failed-only qualification.',
             'phase_native_default_realaccounts': 'OPEN / realaccounts BLOCKED P7P8'}
(D / 'DIAGNOSIS.json').write_bytes((json.dumps(diagnosis, indent=2) + '\n').encode())
print(json.dumps({'diagnosis_sha256': SHA((D / 'DIAGNOSIS.json').read_bytes()), 'failed_ids': failed_ids,
                  'owner_paths': names[:2], 'HTTP_terminal_HF': record['head'], 'status': 'HTTPW_CLEAN_READY_RELEASE_TO_ROOT_SOURCE_OWNER'}))
