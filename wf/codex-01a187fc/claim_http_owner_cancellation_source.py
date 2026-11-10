from pathlib import Path
from datetime import datetime, timezone
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-http-cleanup-676'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'codex/p5-http-cleanup-676'
assert git('rev-parse', 'HEAD').strip() == '1da2f0f73b8049d90664081e0c9d2e3d2bee1af1'
assert not git('status', '--porcelain=v1', '-uno').strip()
P = W / 'docs/HANDOFF.md'
text = P.read_text(encoding='utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} ROOT HTTP TAKEOVER CLAIM BEFORE SOURCE: Root01a187fc/win-naji succeeds held Recon source at1da SAMEcodex/p5-http-cleanup-676, canonicalRootclaim92590ae92. ONLY tests/contract/transport/test_lifecycle.py append deterministic actualAnyIO originalTCP winner→outercancel boundary +genuine noncancelpositive; reuse existingownedpeer and longfunctionalwait, original4new/originallegacytestAST held. No product/dependency/venv/vendor/globalruntime changes or new clock/deadline. This is causal regression: upstreamAnyIO1367 winnerclose fix absent locked4.15.1, actualPAPERcause stillUNPROVEN. Originald10native92592 failed1 +1da telemetry1PASSe0f5 preserved, no rerun. Rule/source/static/inverse/freeze then Root currentPG/officialfocused firstnew2; no fullgate/deploy/phase claim.'
assert 'ROOT HTTP TAKEOVER CLAIM BEFORE SOURCE' not in text
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
rows = [line for line in text.splitlines() if line.startswith('| P5 HTTP cleanup676 real cancellation peer |')]
assert len(rows) == 1
text = text.replace(rows[0], '| P5 HTTP cleanup676 real cancellation peer | Root01a187fc successor / win-naji; SAMEbranch1da | CLAIMED test-only originalTCP winner outercancel+noncancelpositive; original4+product byteheld. Upstream1367 sourcegap hypothesis, actualcausalnew2 UNRUN. d10native1FAIL2PASS92592 and1datelemetry1PASSe0f5 retained, no failure closure/PAPERcause/dependencychange/phase acceptance. |', 1)
P.write_text(text, encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
print(git('commit', '-m', 'docs: claim physical connection ownership cancellation regression'))
print(git('push', 'origin', 'codex/p5-http-cleanup-676'))
print('CLAIM', git('rev-parse', 'HEAD').strip())
