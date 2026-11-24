"""Prepare one exact durable coordination row; checked_commit owns commit/push."""
from pathlib import Path
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-coordination-01a20b61')
head,anchor,rowfile=sys.argv[1:]
if subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD'],text=True).strip()!=head:
    raise RuntimeError('Coordination moved')
row=Path(rowfile).read_text(encoding='utf-8').strip()+'\n\n'
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
t=raw.decode('utf-8')
if t.count(anchor)!=1 or row.strip() in t:
    raise RuntimeError('Unexpected/repeated coordination row')
if p.read_bytes()!=raw:
    raise RuntimeError('Concurrent writer')
p.write_bytes(t.replace(anchor,row+anchor,1).encode('utf-8'))
print('Prepared one durable row')
