from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / '.claude/worktrees/codex-p5-e0-guardrails'
branch = 'codex/p5-e0-guardrails'
base = '15ee2dd3832ade29e1a182801d98aa760d1b0dbf'
assert not path.exists()
claim = (root / 'docs/HANDOFF.md').read_text(encoding='utf-8')
assert 'P5 E0 independent guardrail preparation' in claim and 'CONTINUE AUTHORIZED THROUGH PHASE5' in claim
log = (root / '.git/sync-state/watch.log').read_text(encoding='utf-8', errors='replace')
assert 'at d3e3c054' in log and 'conflicts 0' in log
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '-b', branch, str(path), base], cwd=root, check=True)
print(json.dumps({'path': str(path), 'branch': branch, 'base': base,
                  'claim_sync_evidence': 'Background watch completed at d3e3c054; manual sync invocations encountered active background lock. No lock removed, background claim synchronization verified.'}), flush=True)
