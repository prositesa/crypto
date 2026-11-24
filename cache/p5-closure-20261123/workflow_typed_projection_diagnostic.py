"""Root's changed-input diagnostic, using the unchanged official receipt tools."""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
SOURCE = ROOT / '.cache/p5-workers/core'
CANON = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '1b6f8efa639002eb262e15287c3481e97032db7b'
LABEL = 'DIAG-P5-TYPED-1b6f8e-B'
PARENT = CANON / '.cache/integration/frozen'
FROZEN = PARENT / LABEL
EVIDENCE = CANON / '.cache/integration/p5-closure-20261123/fill-protection-20261124'
OUT = EVIDENCE / LABEL

spec = importlib.util.spec_from_file_location(
    'prior_fill_workflow', SOURCE / '.cache/fill-protection-20261124/workflow_transient_suite.py'
)
common = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = common
spec.loader.exec_module(common)
common.HEAD, common.LABEL, common.FROZEN, common.OUT = HEAD, LABEL, FROZEN, OUT
guard_spec = importlib.util.spec_from_file_location(
    'checked_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py'
)
guard = importlib.util.module_from_spec(guard_spec)
guard_spec.loader.exec_module(guard)


def run_checked(args, *, cwd=SOURCE):
    assert args[0] == 'git'
    return guard.runner(['git', '-C', str(cwd), *args[1:]])


def prepare():
    before_source = common.workflow.receipt.ident(SOURCE)
    assert not before_source['status_porcelain']
    run_checked(['git', 'merge-base', '--is-ancestor', HEAD, before_source['head']])
    diff = run_checked(['git', 'diff', '--name-only', HEAD, before_source['head'], '--', 'src', 'tests'])
    assert not diff.stdout, 'Source/test bytes moved since reviewed/pre-gated source'
    review_path = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
    review = json.loads(review_path.read_text(encoding='utf-8'))
    assert review['head'] in {HEAD, 'b31a1f97aa7291c262ecbdee6ebd470485021ed0'}
    assert review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
    assert review['findings'] == [] and review['production_source_findings'] == []
    pg = json.loads((EVIDENCE / 'PG-P5-LIQ-1b6f8e/result.json').read_text(encoding='utf-8'))
    assert pg['head'] == HEAD and pg['exit'] == 0
    assert common.workflow.receipt.unchanged(pg['before'], pg['after'])
    old = json.loads((EVIDENCE / 'DIAG-P5-LIQ-19865d-B/terminal-summary.json').read_text(encoding='utf-8'))
    nodes = [item.removeprefix('failed: ') for item in old['findings'] if item.startswith('failed: ')]
    assert len(nodes) == 13 and len(set(nodes)) == 13
    nodes.append('tests/unit/paper/test_venue.py::test_genesis_refusal_under_another_configuration_is_not_sent')
    assert len(set(nodes)) == 14
    OUT.mkdir(parents=True, exist_ok=False)
    common.save('selection.json', {
        'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'nodes': nodes,
        'reason': 'Thirteen actual19865 failures after typed-projection repair, plus foreign-genesis refusal because its adjacent initial-clock classification changed. No replay of149 prior passes or codec baseline.',
        'full_selector_remaining': '46B paths and A1 remain OPEN; this is not that qualification.',
    })
    common.docker('before')
    assert FROZEN.resolve().parent == PARENT.resolve() and not FROZEN.exists()
    result = run_checked(['git', 'worktree', 'add', '--detach', str(FROZEN), HEAD])
    (OUT / 'worktree-add.stdout.txt').write_bytes(result.stdout)
    (OUT / 'worktree-add.stderr.txt').write_bytes(result.stderr)
    before = common.workflow.receipt.ident(FROZEN)
    assert before['head'] == HEAD and before['detached'] and not before['status_porcelain']
    tools = [CANON / '_wf/claude-85437152' / name for name in ('pregate.py', 'qualify.py', 'run_with_receipt.py')]
    common.save('plan.json', {
        'scope': 'DIAGNOSTIC_NOT_QUALIFYING', 'head': HEAD, 'label': LABEL,
        'target': 'x86', 'source': str(SOURCE), 'source_state': before_source,
        'frozen': str(FROZEN), 'before': before, 'nodes': nodes,
        'prepared_utc': datetime.now(timezone.utc).isoformat(),
        'review': {'path': str(review_path), 'sha256': hashlib.sha256(review_path.read_bytes()).hexdigest(),
                   'reviewed_head': review['head'], 'current_delta_closed': review['head'] == HEAD,
                   'policy': 'Same integrated review extends in parallel; bounded diagnostic does not waive review before merge.'},
        'full_pg_head': HEAD, 'full_pg_exit': 0,
        'tools': {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in tools},
        'purpose': 'Root selected changed14 only. Same strict constructors, original clock counts/deadlines/FULL and financial guards. No native or phase acceptance.',
    })


if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare()
    elif sys.argv[1] == 'run':
        plan = json.loads((OUT / 'plan.json').read_text(encoding='utf-8'))
        code, _ = common.workflow.receipt.run_receipted(
            FROZEN, LABEL, ['pytest', '--leg', 'B', '--label', LABEL, '--', *plan['nodes']],
            diagnostic=True, expected=plan['before'],
        )
        raise SystemExit(code)
    elif sys.argv[1] == 'finish':
        common.finish()
    else:
        raise ValueError(sys.argv[1])
