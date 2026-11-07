from pathlib import Path
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
p=W/'docs/HANDOFF.md'; old=p.read_bytes(); text=old.decode('utf-8')
suffix=' CLAIM SUPPLEMENT BEFORE ROW EDIT: actual222-anchor preflight found exactly E14R-R12 missing after original _released became async; Root additionally owns exec.json ONLY E14R-R12 await-token anchor retarget. Preserve original whole NOT_SENT-branch-deletion fault/replacement/killer, every other target row exact. Preparation lookup/syntax/type errors before native retained; no relaxed grammar or source identity. Original actualwholeRED and focused23 remain separate.'
lines=text.splitlines()
for i,x in enumerate(lines):
    if x.startswith(('- **ROOT native async publication seam CURRENT:**','| Native async publication seam |')):
        lines[i]=x.rstrip(' |')+suffix+(' |' if x.startswith('|') else '')
assert p.read_bytes()==old
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim exact affected TWAP await mutation anchor'],['git','push','origin','HEAD']]: subprocess.run(a,cwd=W,check=True)
