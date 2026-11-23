"""Causal fixture experiment: keep genuine exchange peer live during setting preparation."""
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

repo = Path('C:/Users/NSDAA/CRYPTO')
workspace = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
working = workspace / '.cache/p5-diag-setting-age'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args, cwd=repo):
    return subprocess.run(['git', '-C', str(cwd), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert not git('status', '--porcelain', cwd=working)
path = working / 'tests/unit/service/test_native_paper_system_journal.py'
text = path.read_text(encoding='utf-8')
name = 'test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history'
node = next(node for node in ast.parse(text).body if isinstance(node, ast.FunctionDef) and node.name == name)
lines = text.splitlines(keepends=True)
body = ''.join(lines[node.lineno - 1:node.end_lineno])
start = body.index('            intake = await original.intake.evaluate(')
end_line = '            result = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)\n'
end = body.index(end_line, start) + len(end_line)
old = body[start:end]
new = ('            # The production exchange remains live during collection and the setting write.\n'
       '            await actor_cases._resume_declared_peer(original)\n'
       '            try:\n' + ''.join('    ' + line for line in old.splitlines(keepends=True)) +
       '            finally:\n'
       '                active.case.peer_quiet[0] = True\n'
       '                active.case.peer_emitting[0] = False\n')
body = body[:start] + new + body[end:]
lines[node.lineno - 1:node.end_lineno] = [body]
updated = ''.join(lines)
ast.parse(updated)
with path.open('w', encoding='utf-8', newline='') as output:
    output.write(updated)
git('add', '--', 'tests/unit/service/test_native_paper_system_journal.py', cwd=working)
git('commit', '-m', 'DIAGNOSTIC NEVER MERGE: causal live-peer experiment for stale native setting funding', cwd=working)
head = git('rev-parse', 'HEAD', cwd=working)
git('push', 'origin', 'codex/p5-diag-setting-age-20261123', cwd=working)
frozen = workspace / f'.cache/p5-diag-setting-frozen-{head[:8]}'
git('worktree', 'add', '--detach', str(frozen), head)
label = 'DIAG-P5-LIVESETTING-20261123-B'
selector = f'tests/unit/service/test_native_paper_system_journal.py::{name}[none]'
metadata = {'utc': datetime.now(timezone.utc).isoformat(), 'head': head, 'label': label,
            'frozen': str(frozen), 'selector': selector, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING',
            'changed_input': 'actual loopback peer emits through intake and setting prepare; all freshness bounds unchanged',
            'measured_prior': 'funding age4706-4713ms exceeds configured4000ms; every other predicate true'}
(repo / '.cache/integration/p5-closure-20261123/live-setting-experiment.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
print(json.dumps(metadata, indent=2), flush=True)
command = [sys.executable, '-I', str(repo / '_wf/claude-85437152/run_with_receipt.py'), str(frozen), label,
           '--diagnostic', 'pytest', '--leg', 'B', '--label', label, '--', '--capture=tee-sys', selector]
raise SystemExit(subprocess.run(command, cwd=repo, env=env).returncode)
