from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root / '.cache/continuation-20261024'
lock = root / '.git/sync-state/lock'
print('LOCK', json.dumps({'exists': lock.exists(), 'mtime': lock.stat().st_mtime if lock.exists() else None, 'content': lock.read_text(encoding='utf-8')[:1000] if lock.is_file() else None}))
for relative in ['windows-runtime-audit/secondary-docs-proposal/proposal.json', 'windows-runtime-audit/secondary-docs-proposal/qsi3-a3-addendum.json', 'windows-runtime-audit/linux-vault-recovery/format-key-proposal/proposal.json']:
    p = base / relative
    obj = json.loads(p.read_text(encoding='utf-8'))
    print(relative, json.dumps(obj, ensure_ascii=False)[:11000])
for t in (root, tree):
    r = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'status', '--short', '--branch'], cwd=t, capture_output=True, text=True, encoding='utf-8')
    print(str(t), r.returncode, r.stdout, r.stderr)
