from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
def out(*a):return subprocess.check_output(['git',*a],cwd=ROOT,encoding='utf-8').strip()
assert out('branch','--show-current')=='main'
assert not out('status','--porcelain','docs/HANDOFF.md')
assert not out('diff','--cached','--name-only')
source=(WORK/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefixes=(
    '- **P6 R12 SBox STATUS source CURRENT',
    '- **P6 R12 Root STATUS source CURRENT',
    '| P6 R12 SBox STATUS binding/execution/output |',
    '| P6 P0 cross-container identity |',
    '| P6 R12 cancellation context lifetime |',
)
p=ROOT/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for prefix in prefixes:
    current=[x for x in source if x.startswith(prefix)];assert len(current)==1,prefix
    at=[i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(at)<=1,prefix
    if at:lines[at[0]]=current[0]
    elif prefix.startswith('|'):
        where=next(i for i,x in enumerate(lines) if x.startswith('| Phase 6 full closure ('))
        lines.insert(where+1,current[0])
    else:
        where=next(i for i,x in enumerate(lines) if x.startswith('## Now (current entries only;'))
        lines.insert(where+1,current[0])
assert p.read_bytes()==before
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): expose current STATUS source, cancellation and P0 claims'],['git','push','origin','main']):subprocess.run(argv,cwd=ROOT,check=True)
print('Only current ROOT-owned STATUS/cancellation/P0 pointers copied; other owners preserved.',flush=True)
