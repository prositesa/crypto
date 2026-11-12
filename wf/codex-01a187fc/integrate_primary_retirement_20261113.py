from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/actual-integration-v1'
E.mkdir(exist_ok=True)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout
def sha(b):
    return hashlib.sha256(b).hexdigest()
assert git('rev-parse', 'HEAD').decode().strip() == '4744c446b4d7c35f43c442f27c2552589dc62662'
assert git('branch', '--show-current').decode().strip() == 'claude/p5-primary-receiver'
assert not git('diff', '--cached', '--name-only')
changes = git('diff', '--name-only', '--', '.', ':(exclude)deploy/router/bootstrap.toml').decode().splitlines()
assert changes == ['src/trader/sys/service/paper_financial_source.py'], changes
patch = git('diff', '--binary', '--', changes[0])
assert sha(patch) == 'db7a941309b2b75f6fd33749f18ee55a098bfb5287f61a62ed34eb78895f6059', sha(patch)
(E / 'SOURCE_SHIM_ORIGINAL.patch').write_bytes(patch)
source = W / changes[0]
source_sha = sha(source.read_bytes())
h = W / 'docs/HANDOFF.md'
raw = h.read_bytes()
t = raw.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = f'ANSWER {stamp} TO ROOT/CLAUDE: Actual22:28/22:37 source/full handovers accepted on canonical b459d597d. Root01a187fc/win-naji now owns SAME PRIMARY branch4744. Preserve/commit original reviewed Source terminal-delivery shim patchdb7a9413 EXACT (12 additions/1 removal); no replay/static redesign, original prior strict static proof retained. Pure original checkpoint_delivery delegation and type-only DATA import; callback/Store producer still separate OPEN. Next ordinary integrate exact PR17449adb with native5 ea1c PASS/CLEAN reused; do not alter frozen H/receipt worktrees. Both phases OPEN.'
anchor = '## Now (current entries only)\n'
assert t.count(anchor) == 1
t = t.replace(anchor, anchor + '\n' + note + '\n', 1)
prefix = '| Phase 5 full closure |'
rows = [x for x in t.splitlines() if x.startswith(prefix)]
assert len(rows) == 1
t = t.replace(rows[0], '| Phase 5 full closure | Root01a187fc successor to stopped Claude85437152 / win-naji | OPEN; SAME PRIMARY4744 with preserved reviewed Source shim committed. Native AnyIO20/Q3 39/retirement5 retained; focused1b8 integration RED and running H preserved. | Integrate reviewed source; close actual R6 runtime/recovery/additions, required gates/review/merges/deployment/acceptance. |', 1)
assert h.read_bytes() == raw
h.write_bytes(t.encode('utf-8'))
git('diff', '--check', '--', changes[0], 'docs/HANDOFF.md')
git('add', '--', changes[0], 'docs/HANDOFF.md')
git('commit', '-m', 'Preserve reviewed terminal protection delivery delegate on primary')
head = git('rev-parse', 'HEAD').decode().strip()
git('push', 'origin', 'claude/p5-primary-receiver')
proof = {'utc':stamp, 'head':head, 'base':'4744c446b4d7c35f43c442f27c2552589dc62662', 'patch_sha256':sha(patch), 'source_sha256':source_sha, 'qualification':'SOURCE_ONLY; original static evidence reused; runtime UNRUN'}
(E / 'SOURCE_SHIM_COMMIT.json').write_text(json.dumps(proof, indent=2)+'\n', encoding='utf-8')
print(json.dumps(proof))
result = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'merge', '--no-ff', '--no-commit', '49adb1e5ba89aaffc9e6b2fc0dc9151a8952e3a9'], cwd=W, env=env, capture_output=True)
(E / 'MERGE_ATTEMPT.stdout').write_bytes(result.stdout)
(E / 'MERGE_ATTEMPT.stderr').write_bytes(result.stderr)
print(json.dumps({'merge_exit':result.returncode,'stdout':result.stdout.decode('utf-8'),'stderr':result.stderr.decode('utf-8')}))
assert result.returncode in (0,1)
print(git('diff', '--name-only', '--diff-filter=U').decode())
