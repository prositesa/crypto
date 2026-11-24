"""Record the actual three-way native result and release each phase's independent target."""
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path

canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/router-three-container-20261124'
plan = json.loads((area / 'plan.json').read_bytes())
jobs = []
starts, minimum_ends = [], []
for item in plan['jobs']:
    output = Path(item['output'])
    result = json.loads((output / 'result.json').read_bytes())
    summary = json.loads((output / 'summary.json').read_bytes())
    assert result['exit'] == 0 and result['worktree_removed'] and result['native_removed']
    assert summary['head'] == plan['head'] and summary['machine'] == 'aarch64'
    assert summary['complete'] and summary['router']['removed'] and summary['verdict'] == 'GREEN'
    step = summary['steps']['pytest-B']
    assert step['report']['outcomes'] == {'passed': 96} and not step['report']['failures']
    assert not step['report']['skips'] and step['report']['deselected'] == 0
    start = datetime.datetime.fromisoformat(summary['started_utc'])
    known_seconds = sum(part.get('seconds', 0) for part in summary['steps'].values())
    starts.append(start)
    minimum_ends.append(start + datetime.timedelta(seconds=known_seconds))
    jobs.append({**result, 'native_started_utc': summary['started_utc'],
        'known_step_seconds_lower_bound': known_seconds,
        'pytest_step_seconds': step['seconds'], 'passed': 96, 'max_rss_kib': summary['max_rss_kib']})
overlap = (min(minimum_ends) - max(starts)).total_seconds()
assert overlap > 5  # Same router UTC and known durations give a conservative job-overlap bound.
metrics = json.loads((area / 'metrics-r1.json').read_bytes())
assert metrics['status'] == 'TERMINAL_OBSERVATION'
record = {'status': 'GREEN_BOUNDED_THREE_NATIVE_JOBS', 'phase_acceptance': False,
    'head': plan['head'], 'jobs': jobs, 'passed_total': 288,
    'concurrent_native_job_overlap_seconds_lower_bound': round(overlap, 6),
    'overlap_method': 'Each native job lasts at least the sum of its reported timed steps; all starts use the same router UTC. Untimed snapshot/venv/tree work can only increase that duration.',
    'load_memory_observation': 'Metrics began near completion, not a peak trace: load2.98 on16CPUs, MemAvailable15224976kB; per-job reported maxRSS is retained separately. PSI paths absent errno2, not zero pressure.',
    'limits': 'Short representative SQLite FULL/commit/rollback/audit/crash/NVMe workload; not a full phase gate or guarantee for every future heavy workload. Original unsupported-argument refusals preserved; default Hypothesis generation, no claimed common seed.',
    'normal_native_limit': 3, 'one_per_target': {'phase5': 'test3', 'phase6': 'test', 'phase7': 'test2'}}
report = area / 'capacity-result.json'
assert not report.exists()
report.write_text(json.dumps(record, indent=2), encoding='utf-8')


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


guard = module('git_guard', Path(__file__).with_name('checked_git_evidence.py'))
commit = module('commit_guard', canon / '_wf/codex-01a20b61/checked_commit.py')


def git(*args):
    return guard.git(canon, *args)


assert git('branch', '--show-current') == 'main' and not git('status', '--porcelain')
git('fetch', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
head = git('rev-parse', 'HEAD')
names = ['AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'docs/spec/mistakes-ledger.md']
before = {name: (canon / name).read_bytes() for name in names}
texts = {name: value.decode() for name, value in before.items()}
old = 'At most two normal native jobs while capacity remains unproved; the user-authorized bounded capacity probe runs all three simultaneously. Record the measured result before changing the normal limit.'
assert texts['AGENTS.md'].count(old) == 1
texts['AGENTS.md'] = texts['AGENTS.md'].replace(old,
    'Up to three native jobs concurrently, one per dedicated target (measured three-way probe 2026-11-24); each phase starts independently. Retain real deadlines and record router load.')
texts['docs/spec/readme-answers.md'] += ('\n\n### ROUTER-THREE-CONTAINER-CAPACITY-20261124 — measured outcome\n\n'
    'Root ran the same current-main aef8ed1219 native diagnostic concurrently on test3/test/test2. '
    'Each passed96, total288, no skipped/deselected/failed cases; all native run directories and owned frozen '
    'trees removed after byte-verified archives. Native intervals prove at least ' + f'{overlap:.3f}' +
    ' seconds of simultaneous job activity. Per-job maxRSS287460/285732/287300KiB; near-completion '
    'load2.98 on16cores and MemAvailable15224976kB were observed, not claimed peak statistics. '
    'The previously required parallel probe is fulfilled for this bounded representative workload. '
    'Normal capacity is now THREE simultaneous native jobs, exactly one each: Phase5=test3, '
    'Phase6=test, Phase7=test2. The phases do not wait for another phase\'s container. Each owner '
    'retains official runner locks, real deadlines and current load observations. This is resource '
    'capacity evidence, not phase acceptance. Evidence: .cache/integration/router-three-container-20261124/capacity-result.json.\n')
lines = texts['docs/HANDOFF.md'].splitlines(keepends=True)
seen = False
for i, line in enumerate(lines):
    if line.startswith('- **ROUTER-PHASE-DEDICATED-TARGETS-20261124 / USER ASSIGNMENT:**'):
        assert not seen
        seen = True
        lines[i] = ('- **ROUTER-PHASE-DEDICATED-TARGETS-20261124 / USER ASSIGNMENT:** '
            'NORMAL CAPACITY NOW3 nativejobs concurrently, one pertarget: Phase5/Root=test3/.5, '
            'Phase6/01a20b61=test/.3, Phase7/01a20b62=test2/.4. TO P6/P7: start ready work '
            'independently now, no cross-phasewait orborrowing; allprobe slots RELEASED. '
            'Actual common-source aef8 three-way nativeR1 passed96each/288total, no skip/deselection/failure; '
            f'conservative nativejoboverlap≥{overlap:.3f}s. MaxRSS287460/285732/287300KiB; nearend '
            'load2.98/16cores, available14.52GiB (notpeaktrace). Archives682cf23e/d5359fe0/68d18fcf '
            'verified, allnative/frozenremoved. Shortcapacityprobe isnot phaseacceptance. '
            'Keep realdeadlines/officialtargetlocks/loadobservations. Evidence '
            '.cache/integration/router-three-container-20261124/capacity-result.json.\n')
assert seen
texts['docs/HANDOFF.md'] = ''.join(lines)
texts['docs/spec/mistakes-ledger.md'] += ('\n\n### Read the closed native CLI before forwarding pytest flags (Root,2026-11-24)\n\n'
    'The first three-way capacity attempt forwarded --hypothesis-seed=20261124 without reading the '
    'actual closed router argument validator. All three calls were refused before any native run; '
    'the wrapper then incorrectly expected a run summary and raised FileNotFoundError. Original '
    'usage receipts were archived and all unrun owned trees removed. The workflow now calls the '
    'actual frozen linux_gate.validate_router_pytest_args before launch, and separately archives '
    'a pre-summary refusal instead of replacing its primary error. The unsupported flag was removed '
    'without changing the runner whitelist; R1 uses default Hypothesis generation and passed96 '
    'on each target. This source/context change is why the new run is valid; neither refusal nor '
    'capacity pass qualifies a phase.\n')
assert git('rev-parse', 'HEAD') == head and not git('status', '--porcelain')
for name in names:
    assert (canon / name).read_bytes() == before[name]
    (canon / name).write_text(texts[name], encoding='utf-8', newline='')
commit.pipeline(canon, 'docs: enable three independent native phase jobs after measured capacity pass', names,
                runner=guard.runner)
git('push', 'origin', 'HEAD:main')
print('CAPACITY3', overlap, 'MAIN', git('rev-parse', 'HEAD'), flush=True)
