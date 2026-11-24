from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
COORD = ROOT / '.cache/market-data-recorder-20261124'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('current_state_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('current_state_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert head == 'ca81e128c7c1bef6424b0896d84cce84eaa309b0' and not g.git(ROOT, 'status', '--porcelain')
root_lines = (ROOT / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines(keepends=True)
prefixes = ('- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-', '- **P5-VERIFIED-SOURCE-UNION-', '- **P5-PR216-CURRENT-MAIN-DOC-UNION-', '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-', '- **Current P5 source:**', '| Phase5 full closure |', '| P5-FILL-PROTECTION-20261124 |')
values = {}
for prefix in prefixes:
    values[prefix], = [row for row in root_lines if row.startswith(prefix)]
assert not g.git(COORD, 'status', '--porcelain')
g.git(COORD, 'fetch', 'origin', 'main')
g.git(COORD, 'merge', '--ff-only', 'origin/main')
before = g.git(COORD, 'rev-parse', 'HEAD')
path = COORD / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
for prefix, value in values.items():
    indices = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    if indices:
        assert len(indices) == 1
        rows[indices[0]] = value
    else:
        anchor, = [i for i, row in enumerate(rows) if row.startswith('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-')]
        rows[anchor:anchor] = [value, '\n']
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = COORD / 'docs/evidence/phase-5/report.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
checkpoint, = [row for row in (ROOT / 'docs/evidence/phase-5/report.md').read_text(encoding='utf-8').splitlines(keepends=True) if row.startswith('Current checkpoint (2026-11-24):')]
index, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[index] = checkpoint
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
c.pipeline(COORD, 'docs: share verified P5 source union and measured action-budget fix', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:main', g.runner, expected_head=before)
main = g.git(COORD, 'rev-parse', 'HEAD')
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=head, main_pointer_head=main, p5_current_source_union={'head':head, 'product_source':'0959cfdaa493e63b5fed248ef076b3b6b8840f4c', 'system_fixture':'e9bc2c027613fd8de95976f004ea70d20537808b', 'fill_observer':'02f238356a415f211f2aa0e16f1eea0af86df4fe', 'one_submit_functional_deadline':True}, p5_latest_runtime={'error_control':{'label':'DIAG-P5-SOURCE-e9bc2c-ERROR', 'passed':1, 'seconds':15.66, 'archive':'7a04fe3ffd80b8ebf34c6ca8809ef76ebe22e46fa74ef440d4f3fbf91bb65786', 'owned_cleanup':True}, 'observer_x86':{'exit':1, 'seconds':30.21, 'archive':'d4f7df09f69c8c3b754c3b9513e5a74d28151bde91eafe2aa172cc128c75fff7'}, 'observer_native':{'exit':1, 'seconds':81.40, 'archive':'05762421ab58981f668a5037448407f3561da2545c5fad8c582da730109885d9', 'actual_return_line':250, 'deadline_expired_ns':6931147773, 'load_samples':18}, 'all_owned_cleanup':True}, root_latest_sync={'session':52933, 'terminal':True, 'exit':1, 'result':'LOCK_HELD_NO_OVERRIDE'}, next='Current ca81 combined full static and SAME context review, then ONE changed original consumer x86/test3+load. Preserve real5s6s and all18/full gates/mutations/release/deploy.', phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_source_reuse'].update(integrated_into_root_carrier=True, status='THREE_REAL_REUSE_RACE_CONTROLS_AND_CHANGED_ERROR_CONTROL_PASS_BOUNDED')
value['p5_carrier_pr'].update(head=head, draft=True, merged=False)
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
for name in ('integrate_verified_source_reuse_and_observer_20261125.py', 'apply_functional_submit_action_budget_20261125.py', 'publish_current_p5_state_20261125.py', 'configure_plan_verify_02f_runs.py', 'checked_configure_prepare.py', 'configure_source_error_fixture_e9bc.py', 'review_system_error_fixture_e9bc.py', 'pregate_combined_ca81_20261125.py', 'extract_source_reuse_after.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'root_head':head, 'main_pointer':main, 'phase_acceptance':False}))
