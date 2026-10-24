from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-phase4-integration'
out=root/'.cache/continuation-20261024/phase4-acceptance-97e/docs-merge-preimages'
out.mkdir(parents=True,exist_ok=True)
pins={}
for stage,label in [(1,'base'),(2,'pr9'),(3,'canonical')]:
 raw=subprocess.check_output(['git','-c','core.fsmonitor=false','show',f':{stage}:docs/HANDOFF.md'],cwd=tree)
 dest=out/label/'docs/HANDOFF.md';dest.parent.mkdir(parents=True,exist_ok=True)
 if dest.exists():assert dest.read_bytes()==raw
 else:dest.write_bytes(raw)
 pins[label]=hashlib.sha256(raw).hexdigest()
text=(tree/'docs/HANDOFF.md').read_text(encoding='utf-8')
lines=text.splitlines()
blocks=[]
for i,line in enumerate(lines):
 if line.startswith('<<<<<<< '):
  mid=next(j for j in range(i+1,len(lines)) if lines[j]=='=======')
  end=next(j for j in range(mid+1,len(lines)) if lines[j].startswith('>>>>>>> '))
  left=lines[i+1:mid];right=lines[mid+1:end]
  item={'start':i+1,'end':end+1,'left_lines':len(left),'right_lines':len(right),'left':left if len(left)<12 else left[:4]+['...']+left[-4:],'right':right if len(right)<12 else right[:4]+['...']+right[-4:]}
  blocks.append(item)
print(json.dumps({'preimages':pins,'conflicts':blocks},ensure_ascii=False,indent=2),flush=True)
