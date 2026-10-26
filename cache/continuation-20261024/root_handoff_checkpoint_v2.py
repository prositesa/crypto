"""ROOT-only exact current-line HANDOFF updates for active claimed trees."""
from pathlib import Path
import subprocess
ROOT=Path('C:/Users/NSDAA/CRYPTO')
ALLOWED=[ROOT,ROOT/'.claude/worktrees/codex-p5-e2-order-state',ROOT/'.claude/worktrees/kimi-p6-chatgpt',ROOT/'.claude/worktrees/codex-p6-b6-link',ROOT/'.claude/worktrees/codex-p6-b7-journal',Path('C:/Users/NSDAA/.codex/worktrees/p6-sf1-read/CRYPTO')]
def checkpoint(repo,replacements,message,extra=()):
 repo=Path(repo); assert repo in ALLOWED
 p=repo/'docs/HANDOFF.md'; before=p.read_bytes(); lines=before.decode('utf-8').splitlines()
 for prefix,value in replacements.items():
  ids=[i for i,x in enumerate(lines) if x.startswith(prefix)]
  assert len(ids)==1,(str(repo),prefix,ids)
  assert value.startswith(prefix),prefix
  lines[ids[0]]=value
 after=('\n'.join(lines)+'\n').encode('utf-8')
 assert p.read_bytes()==before,'concurrent HANDOFF modification'
 if after!=before: p.write_bytes(after)
 subprocess.run(['git','add','--','docs/HANDOFF.md',*extra],cwd=repo,check=True)
 diff=subprocess.run(['git','diff','--cached','--quiet'],cwd=repo,check=False)
 if diff.returncode==1: subprocess.run(['git','commit','-m',message],cwd=repo,check=True)
 else: assert diff.returncode==0
 return subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
