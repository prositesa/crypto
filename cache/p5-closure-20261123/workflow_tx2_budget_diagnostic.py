"""One original consumer measurement; no new clock, timeout or product changes."""
from pathlib import Path
import hashlib
import importlib.util
import json
import sys

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
SOURCE = ROOT / '.cache/p5-workers/core'
CANON = Path('C:/Users/NSDAA/CRYPTO')
HEAD = 'da9cb693d0715d1a100e3a1745f3f4de4bdccb10'
LABEL = 'DIAG-P5-TX2-BUDGET-da9cb6-B'
PARENT = CANON / '.cache/integration/frozen'
FROZEN = PARENT / LABEL
EVIDENCE = CANON / '.cache/integration/p5-closure-20261123/fill-protection-20261124'
OUT = EVIDENCE / LABEL
spec = importlib.util.spec_from_file_location('prior_fill', SOURCE / '.cache/fill-protection-20261124/workflow_transient_suite.py')
common = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = common
spec.loader.exec_module(common)
common.HEAD, common.LABEL, common.FROZEN, common.OUT = HEAD, LABEL, FROZEN, OUT
gs = importlib.util.spec_from_file_location('g', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(gs)
gs.loader.exec_module(guard)

def git(*args):
    return guard.git(SOURCE, *args)

def prepare():
    state = common.workflow.receipt.ident(SOURCE)
    assert not state['status_porcelain']
    guard.runner(['git', '-C', str(SOURCE), 'merge-base', '--is-ancestor', HEAD, state['head']])
    assert not git('diff', HEAD, state['head'], '--', 'src', 'tests', 'scripts')
    assert not git('diff', '1b6f8efa639002eb262e15287c3481e97032db7b', HEAD, '--', 'src', 'scripts')
    node_file = 'tests/unit/service/test_native_paper_fill_protection.py'
    assert git('diff', '--name-only', '950fe93850eb3d9f0fc892f4267dcc178c6a78e7', HEAD, '--', 'tests').splitlines() == [node_file]
    assert hashlib.sha256((SOURCE / node_file).read_bytes()).hexdigest() == 'a89c58322429f2e455ea5ce8580afae243a2c9bb698b819e6db67df20ace0439'
    pg = json.loads((EVIDENCE / 'PG-P5-BUDGET-da9cb6/result.json').read_text(encoding='utf-8'))
    assert pg['head'] == HEAD and pg['exit'] == 0
    review = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.closed-1b6f8e-a7137068.json'
    assert hashlib.sha256(review.read_bytes()).hexdigest() == 'a713706858114c9ae444e98877faee38e11c74f155e100d3364644de90936af6'
    OUT.mkdir(parents=True, exist_ok=False)
    common.docker('before')
    assert FROZEN.resolve().parent == PARENT.resolve() and not FROZEN.exists()
    add = guard.runner(['git', '-C', str(SOURCE), 'worktree', 'add', '--detach', str(FROZEN), HEAD])
    (OUT / 'worktree-add.stdout.txt').write_bytes(add.stdout)
    (OUT / 'worktree-add.stderr.txt').write_bytes(add.stderr)
    before = common.workflow.receipt.ident(FROZEN)
    assert before['head'] == HEAD and before['detached'] and not before['status_porcelain']
    node = node_file + '::test_delayed_fill_reaches_durable_cover_or_flat'
    common.save('plan.json', {'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'head': HEAD, 'source': str(SOURCE),
        'source_state': state, 'frozen': str(FROZEN), 'label': LABEL, 'target': 'x86', 'before': before,
        'nodes': [node], 'full_pg_exit': 0, 'product_source_equals_reviewed_1b6': True,
        'review': {'path': str(review), 'sha256': hashlib.sha256(review.read_bytes()).hexdigest()},
        'probe_review': 'Root direct actual950→da9 diff reviewed: same original _seconds once perpath, existingClock only, actualtargetJob max4/counter; callerWork DATA only; afterhorizon decomposition; originalresults/errors/timeout unchanged. No product Source19 is present in this worker source; its distinct RED does not apply here.',
        'purpose': 'ONE existing real consumer to measure retained queue/availablebudget/lifetime using original uncapped same-deadline samples only. Body/JSON CPU remain unmeasured; no native/phase qualification.'})

if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare()
    elif sys.argv[1] == 'run':
        plan = json.loads((OUT / 'plan.json').read_text(encoding='utf-8'))
        code, _ = common.workflow.receipt.run_receipted(FROZEN, LABEL,
            ['pytest', '--leg', 'B', '--label', LABEL, '--', *plan['nodes']],
            diagnostic=True, expected=plan['before'])
        raise SystemExit(code)
    elif sys.argv[1] == 'finish':
        common.finish()
    else:
        raise ValueError(sys.argv[1])
