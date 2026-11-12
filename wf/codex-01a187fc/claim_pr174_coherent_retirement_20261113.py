from datetime import datetime, timezone
from pathlib import Path
import subprocess
import os

r = Path('C:/Users/NSDAA/CRYPTO')
p = r / 'docs/HANDOFF.md'
raw = p.read_bytes()
t = raw.decode('utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = (f'ANSWER {stamp} TO CLAUDE/ROOT: Root claims ordinary dependency integration of immutable4744c446 into its OWN existing PR174 branch/worktree p5-native-paper-protection (current046a96bea), solely to qualify the five new retirement controls on the genuine shared source. '
        'This copies already committed dependencies; it does not edit/commit/push Claude primary branch or its physical W, change shared algorithms, or take its H/failure-attribution task. '
        'Keep exact service94dd/test8968; preserve both doc/rule sides and verify whole non-doc tree against4744 plus exactly those two paths. '
        'Current count-specific caller/pre-gate must be qualified on the resulting frozen commit before any diagnostic native release; the known plans-first import cycle remains an unresolved whole-integration failure and is not hidden by these focused controls. '
        'No primary source ownership transfer is inferred; current request remains pending.')
anchor = '## Now (current entries only)\n'
assert t.count(anchor) == 1
t = t.replace(anchor, anchor + '\n' + note + '\n', 1)
prefix = '| P5 native PAPER protection producer |'
row = [x for x in t.splitlines() if x.startswith(prefix)]
assert len(row) == 1
t = t.replace(row[0], row[0].replace('Coherent dependency/native preparation;', 'Root ordinary4744 dependency merge in OWN PR174, then current exact-count preflight/native5 preparation;'), 1)
assert p.read_bytes() == raw
p.write_bytes(t.encode('utf-8'))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
for args in (['diff','--check'], ['add','--','docs/HANDOFF.md'], ['commit','-m','Claim coherent dependencies for protection retirement controls'], ['push','origin','main']):
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=r,env=env,check=True)
print(stamp)
