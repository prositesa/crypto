"""One original consumer measurement; no new clock, timeout or product changes."""
from pathlib import Path
import hashlib
import importlib.util
import json
import sys

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
SOURCE = ROOT
CANON = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '905abcc568d3c453d246d533acc8bfc4e333bc2e'
LABEL = 'DIAG-P5-TX2-REPORT-905abc-B'
PARENT = CANON / '.cache/integration/frozen'
FROZEN = PARENT / LABEL
EVIDENCE = CANON / '.cache/integration/p5-closure-20261123/fill-protection-20261124'
OUT = EVIDENCE / LABEL
spec = importlib.util.spec_from_file_location('prior_fill', ROOT / '.cache/p5-workers/core/.cache/fill-protection-20261124/workflow_transient_suite.py')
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
    assert not git('diff', '2a44faba679ae37af3bc3a85a484b4a00cb02b7f', HEAD, '--', 'src', 'scripts')
    node_file = 'tests/unit/service/test_native_paper_fill_protection.py'
    assert git('diff', '--name-only', '2a44faba679ae37af3bc3a85a484b4a00cb02b7f', HEAD, '--', 'tests').splitlines() == [node_file]
    assert hashlib.sha256((SOURCE / node_file).read_bytes()).hexdigest() == '9946ae26191366b874552d6d52387d4cf1a168e7f9216323af3afe2f9ed0cddf'
    pg_path = CANON / '.cache/integration/p5-continuity-20261124/observer-terminal-serialization/PG-P5-OBSERVER-905abc/result.json'
    pg = json.loads(pg_path.read_text(encoding='utf-8'))
    assert pg['head'] == HEAD and pg['exit'] == 0
    review = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
    assert hashlib.sha256(review.read_bytes()).hexdigest() == '9ebf76fa5949924fd63b355f8822b2128f148231dda9be3dae12407be75b4111'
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
        'nodes': [node], 'full_pg_exit': 0, 'product_source_equals_reviewed_current2a44': True,
        'review': {'path': str(review), 'sha256': hashlib.sha256(review.read_bytes()).hexdigest()},
        'probe_review': 'Root direct actual950→da9 diff reviewed: same original _seconds once perpath, existingClock only, actualtargetJob max4/counter; callerWork DATA only; afterhorizon decomposition; originalresults/errors/timeout unchanged. Actual current public/metadata/H3 product source is identical2a44 and same source reviewC0f3; post-original5s association only in the test.',
        'purpose': 'ONE existing real consumer to measure retained queue/availablebudget/lifetime using original uncapped same-deadline samples only. Body/JSON CPU remain unmeasured; no native/phase qualification.'})

if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare()
    elif sys.argv[1] == 'run':
        for name in ('docker-before.json', 'docker-before.stdout.txt', 'docker-before.stderr.txt', 'docker-capacity.json'):
            (OUT / ('prepare-' + name)).write_bytes((OUT / name).read_bytes())
        common.docker('before')
        plan = json.loads((OUT / 'plan.json').read_text(encoding='utf-8'))
        code, _ = common.workflow.receipt.run_receipted(FROZEN, LABEL,
            ['pytest', '--leg', 'B', '--label', LABEL, '--', *plan['nodes']],
            diagnostic=True, expected=plan['before'])
        raise SystemExit(code)
    elif sys.argv[1] == 'finish':
        common.finish()
    elif sys.argv[1] == 'finish-infra':
        plan = json.loads((OUT / 'plan.json').read_text(encoding='utf-8'))
        run = json.loads((CANON / '.cache/integration/receipts' / (LABEL + '.json')).read_text(encoding='utf-8'))
        assert run['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING' and run['state'] == 'TERMINAL'
        assert run['exit'] == 3 and run['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
        assert common.workflow.receipt.unchanged(plan['before'], run['before'])
        assert common.workflow.receipt.unchanged(plan['before'], run['after'])
        assert (OUT / 'cancellation-sent.json').is_file()
        summaries = list((FROZEN / '.cache/linux-gate' / LABEL).glob('run-*/summary.json'))
        # Gate._single returns EXIT_INFRA before creating any summary for no-result137.
        # This branch is salvage/cleanup of an unqualified run, never qualification.
        assert not summaries
        assert any('no result line (exit 137;' in line for line in run['result_lines'])
        common.save('infra-terminal-observation.json', {
            'receipt_exit': 3, 'container_exit': 137, 'original_gate_summary_created': False,
            'scope': run['scope'], 'state': run['state'], 'identity': run['identity'],
            'result_lines': run['result_lines'], 'qualified': False,
        })
        common.save('qualification-refused.json', {
            'reason': 'Official terminal_summary does not qualify a no-result INFRA run; Gate._single created no summary. Original receipt/no-result137 preserved. No summary or guard was fabricated or changed.',
            'qualified': False, 'pytest_outcome': 'UNAVAILABLE', 'timing_facts': 'UNAVAILABLE',
        })
        common.docker('after')
        archive, digest = common.workflow.archive_logs(OUT, FROZEN, LABEL)
        common.save('archive.json', {'path': str(archive), 'sha256': digest})
        common.workflow.cleanup(FROZEN, PARENT, SOURCE, plan['before'])
        assert not FROZEN.exists()
        common.save('cleanup.json', {'frozen': str(FROZEN), 'removed': True, 'terminal_exit': 3,
                                     'owned_containers_absent': True, 'qualified': False})
        print(json.dumps({'archive': str(archive), 'sha256': digest, 'frozen_removed': True,
                          'verdict': 'INFRA_NO_RESULT', 'qualified': False}))
    else:
        raise ValueError(sys.argv[1])
