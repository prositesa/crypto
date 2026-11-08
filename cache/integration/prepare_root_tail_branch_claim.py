from pathlib import Path
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-control-native-tail'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode().strip()
assert git('rev-parse','HEAD')=='b2d8e0bb5e6dafebdaacfe31cecbd3b26fbb7263'
assert not git('status','--porcelain')
source=R/'docs/HANDOFF.md';data=source.read_bytes();assert b'Root CLAIM existingARM16MiB/default500' in data
assert source.read_bytes()==data;(W/'docs/HANDOFF.md').write_bytes(data)
for args in [('diff','--check'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: claim exact native control tail optimization before source changes'),('push','-u','origin','codex/p6-control-native-tail')]:subprocess.run(['git',*args],cwd=W,check=True)
print(git('rev-parse','HEAD'))
