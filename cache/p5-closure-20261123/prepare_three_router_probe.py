"""Claim and freeze the user's joint three-container native capacity measurement."""
import importlib.util
import json
from pathlib import Path

canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/router-three-container-20261124'


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


guard = module('git_guard', Path(__file__).with_name('checked_git_evidence.py'))
commit = module('commit_guard', canon / '_wf/codex-01a20b61/checked_commit.py')
receipt = module('receipt', canon / '_wf/claude-85437152/run_with_receipt.py')


def git(*args):
    return guard.git(canon, *args)


assert not area.exists()
assert git('branch', '--show-current') == 'main' and not git('status', '--porcelain')
git('fetch', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
head = git('rev-parse', 'HEAD')
names = ['AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md']
before = {name: (canon / name).read_bytes() for name in names}
texts = {name: value.decode() for name, value in before.items()}
decision = 'ROUTER-THREE-CONTAINER-CAPACITY-20261124'
assert decision not in texts['docs/spec/readme-answers.md']
old = 'At most two simultaneous native jobs until a measured three-container parallel probe proves capacity.'
assert texts['AGENTS.md'].count(old) == 1
texts['AGENTS.md'] = texts['AGENTS.md'].replace(old,
    'At most two normal native jobs while capacity remains unproved; the user-authorized bounded capacity probe runs all three simultaneously. Record the measured result before changing the normal limit.')
texts['docs/spec/readme-answers.md'] += ('\n\n## ' + decision + ' (2026-11-24)\n\n'
    'المستخدم: «قيسهم عشان في ٣ مهام شغاله ٥ ٦ ٧ وابي تعجلون كلكم يعني ماتنتظرون بعض عالراوتر لازم تعجلون». '
    'Root executes a bounded joint native capacity probe concurrently on the three already dedicated '
    'targets: Phase5 test3/.5, Phase6 test/.3, Phase7 test2/.4. This explicitly permits three '
    'simultaneous probe jobs. Measure actual overlap, load, memory, test outcome and runner cleanup; '
    'if supported, record three concurrent normal jobs, one per phase, without waiting for another '
    'phase\'s container. A probe is not phase acceptance and never changes real deadlines, guards, '
    'RouterOS or production. Ordinary jobs stay at two pending the actual measured result.\n')
lines = texts['docs/HANDOFF.md'].splitlines(keepends=True)
seen = False
for i, line in enumerate(lines):
    if line.startswith('- **ROUTER-PHASE-DEDICATED-TARGETS-20261124 / USER ASSIGNMENT:**'):
        assert not seen
        seen = True
        lines[i] = ('- **ROUTER-PHASE-DEDICATED-TARGETS-20261124 / USER ASSIGNMENT:** Phase5=test3/.5, '
            'Phase6=test/.3, Phase7=test2/.4. User now explicitlyrequests actual3-way measurement '
            '(ROUTER-THREE-CONTAINER-CAPACITY-20261124). Rootclaims all3 briefly for ONE concurrent '
            'infra diagnostic using existing SQLite FULL/commit/rollback/audit/crash-recovery and '
            'real-NVMe volume cases on the SAME current-main source/seed. Labels '
            'DIAG-ROUTER-3WAY-P5-20261124-B, P6 andP7 equivalents; official detached receipts only, '
            'no production tests orRouterOSchange. P6/P7 keep sourcework moving; normal native '
            'starts resume on own dedicatedtarget after this bounded probe releases it. '
            'Rootrecordsactual overlap/load/memory/outcomes before adoptingnormal3. '
            'OldP5SYSTEM57 diagnosticterminal/removed/archive08e52cb0/frozenremoved.\n')
assert seen
texts['docs/HANDOFF.md'] = ''.join(lines)
assert git('rev-parse', 'HEAD') == head and not git('status', '--porcelain')
for name in names:
    assert (canon / name).read_bytes() == before[name]
    (canon / name).write_text(texts[name], encoding='utf-8', newline='')
# The existing pipeline intentionally permits docs only when pushing main; this instruction
# update is committed with the same ownership/whitespace checks, then pushed explicitly.
commit.pipeline(canon, 'docs: authorize measured simultaneous native capacity probe on three targets', names,
                runner=guard.runner)
git('push', 'origin', 'HEAD:main')
head = git('rev-parse', 'HEAD')
area.mkdir(parents=True)
plan = {'status': 'PREPARED_3WAY_NOT_QUALIFYING', 'head': head,
    'router_reason': 'User-authorized actual simultaneous CPU/SQLite FULL/NVMe capacity, changed concurrency input; not phase qualification.',
    'selectors': ['tests/unit/store/test_store_properties.py', 'tests/unit/store/test_e4_audit.py',
                  'tests/unit/store/test_fault_kill.py', 'tests/unit/store/test_volume.py'],
    'jobs': []}
for phase, target in ((5, 'test3'), (6, 'test'), (7, 'test2')):
    label = f'DIAG-ROUTER-3WAY-P{phase}-20261124-B'
    frozen = canon / '.cache/integration/frozen' / label
    assert not frozen.exists()
    git('worktree', 'add', '--detach', str(frozen), head)
    identity = receipt.ident(frozen)
    assert identity['head'] == head and identity['detached'] and not identity['status_porcelain']
    output = area / label
    output.mkdir()
    plan['jobs'].append({'phase': phase, 'target': target, 'label': label,
                        'frozen': str(frozen), 'before': identity, 'output': str(output)})
(area / 'plan.json').write_text(json.dumps(plan, indent=2), encoding='utf-8')
print(json.dumps(plan), flush=True)
