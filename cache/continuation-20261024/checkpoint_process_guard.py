from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024/linux-runtime-reconciliation'
source = base/'process-guard-candidate/source'
out = base/'process-guard-checkpoint'
assert not out.exists()
out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t, *a):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=t, text=True, encoding='utf-8').strip()
ready = base/'process-guard-candidate/proof/source-ready.json'
assert sha(ready) == '11a79ddf4054d0ece02d5f0a7c3c96e2ee89649b5ff6e3ab094cd25fdb56ed1a'
peer = base/'process-guard-candidate/proof/kr4-independent-review.json'
assert sha(peer) == 'f20e665da9f8a8f0fc8830acdcb3f80a1205433558e0e6267ad998dd48bb2f43'
details = json.loads(ready.read_text())
assert not git(tree, 'status', '--porcelain')
for name, digest in details['files'].items():
    assert sha(source/name) == digest
    assert not (tree/name).exists(), name
for name in details['files']:
    p = tree/name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((source/name).read_bytes())
updates = []
for number, t in enumerate((tree, root)):
    p = t/'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8')
    (out/f'{number}.HANDOFF.before.md').write_bytes(raw)
    a = text.index('## Now (')
    b = text.index('## Work board (', a)
    now = text[a:b]
    old = ('  Both secret-capable composition branches call guard_process first before protected\n'
           '  backend imports/key intake. Public market/risk dispatch stays cold with no Vault\n'
           '  imports; guard-first means before any secret, not importing Vault on public routes.\n')
    new = ('  Both secret-capable composition branches must call guard_process before actual key\n'
           '  intake/derive/generate/FileVault construction or operations. Existing eager package\n'
           '  definition imports are not claimed pre-import hardened; preserve their current\n'
           '  no-key import-time hygiene. Public market/risk stays cold with no Vault imports.\n'
           '  ROOT guard2 source11a79ddf/peerf20e665d is applied in the task worktree in this\n'
           '  checkpoint: Ruff/format GREEN, actual-worktree mypy and11 native cases PENDING.\n')
    assert now.count(old) == 1
    text = text[:a]+now.replace(old, new, 1)+text[b:]
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith('| Linux process memory guard |'):
            parts = line.split('|')
            parts[3] = ' SOURCE CHECKPOINT exact2 d0fb9498/de8aa832 in task worktree, source11a79ddf/independentpeerf20e665d CLOSED. Ruff/format GREEN; actualWT mypy/native11 PENDING. Native PR_SET_DUMPABLE0+GET/RLIMIT_CORE0/umask077, fixed refusal; all tests in children. Integration must guard before actual secret custody; eager package definition imports are not claimed hardened. No fullL6/CLI acceptance. '
            lines[i] = '|'.join(parts)
    text = '\n'.join(lines)+'\n'
    assert p.read_bytes() == raw
    p.write_text(text, encoding='utf-8', newline='\n')
    paths = [*details['files'], 'docs/HANDOFF.md'] if t == tree else ['docs/HANDOFF.md']
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *paths], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *paths], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'vault: guard Linux process before secret custody with native child controls'], cwd=t, check=True)
    branch = git(t, 'branch', '--show-current')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    updates.append({'branch': branch, 'head': git(t, 'rev-parse', 'HEAD')})
result = {'updates': updates, 'files': details['files'], 'source_ready_sha256': sha(ready), 'peer_sha256': sha(peer), 'native': 0, 'actualWT_mypy': 'PENDING', 'full_runtime_migration': 'OPEN'}
(out/'receipt.json').write_text(json.dumps(result, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(result), flush=True)
