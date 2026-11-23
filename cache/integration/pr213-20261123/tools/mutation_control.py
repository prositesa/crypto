"""Prove the two existing controls detect a missing real traceback safety argument."""
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

repo = Path('C:/Users/NSDAA/CRYPTO')
evidence = repo / '.cache/integration/pr213-20261123'
plan = json.loads((evidence / 'plan.json').read_text(encoding='utf-8'))
working = repo / '.claude/worktrees/fz-codex/pr213-mut-no-tb'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args, cwd=repo):
    return subprocess.run(['git', '-C', str(cwd), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert not working.exists()
git('worktree', 'add', '--detach', str(working), plan['head'])
path = working / 'scripts/linux_gate.py'
before = path.read_bytes()
needle = b'        SHORT_TRACEBACK, "-q", *extra,'
assert before.count(needle) == 1
after = before.replace(needle, b'        "-q", *extra,', 1)
ast.parse(after.decode('utf-8'))
path.write_bytes(after)
assert git('diff', '--name-only', cwd=working) == 'scripts/linux_gate.py'
git('add', '--', 'scripts/linux_gate.py', cwd=working)
git('commit', '-m', 'MUTANT ONLY: omit short traceback flag to prove PR213 controls; never merge', cwd=working)
head = git('rev-parse', 'HEAD', cwd=working)
assert not git('status', '--porcelain', cwd=working)
patch = git('diff', plan['head'], head, '--', 'scripts/linux_gate.py', cwd=working)
(evidence / 'mutation-no-tb.patch').write_text(patch + '\n', encoding='utf-8')
selectors = [
    'tests/unit/scaffold/test_linux_gate.py::test_the_pytest_command_records_every_outcome_and_runs_every_module',
    'tests/unit/scaffold/test_linux_gate_router.py::test_a_router_leg_prints_short_tracebacks_without_argument_reprs',
]
for selector in selectors:
    filename, name = selector.split('::')
    assert any(isinstance(node, ast.FunctionDef) and node.name == name
               for node in ast.parse((working / filename).read_text(encoding='utf-8')).body)
label = 'MUT-PR213-NO-TB-20261123-B'
metadata = {'utc': datetime.now(timezone.utc).isoformat(), 'original_head': plan['head'],
            'mutation_head': head, 'worktree': str(working), 'label': label,
            'expected': 'RED: both existing controls must fail when the argument is removed',
            'scope': 'DIAGNOSTIC_NOT_QUALIFYING; never merge mutation', 'selectors': selectors,
            'outer_tb_option': 'Only bounds the diagnostic log; each control constructs its own independent command'}
(evidence / 'mutation-plan.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
print('MUTATION CONTROL', head, 'expected RED; actual PR head remains', plan['head'], flush=True)
command = [sys.executable, '-I', str(repo / '_wf/claude-85437152/run_with_receipt.py'),
           str(working), label, '--diagnostic', 'pytest', '--leg', 'B', '--label', label,
           '--', '--tb=short', *selectors]
raise SystemExit(subprocess.run(command, cwd=repo, env=env).returncode)
