import json
from pathlib import Path
import subprocess
import sys
repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
paths=subprocess.run(['git','diff','--name-only','--diff-filter=U'],cwd=repo,capture_output=True,text=True,check=True).stdout.splitlines()
for name in paths:
    if len(sys.argv)>1 and not any(value in name for value in sys.argv[1:]): continue
    lines=(repo/name).read_text(encoding='utf-8').splitlines()
    conflicts=[]
    i=0
    while i<len(lines):
        if lines[i].startswith('<<<<<<<'):
            start=i
            j=next(j for j in range(i+1,len(lines)) if lines[j]=='=======')
            k=next(k for k in range(j+1,len(lines)) if lines[k].startswith('>>>>>>>'))
            a,b=lines[i+1:j],lines[j+1:k]
            conflicts.append({'line':start+1,'ours_n':len(a),'main_n':len(b),'ours':[row[:180] for row in a[:3]],'main':[row[:180] for row in b[:3]]})
            i=k+1
        else: i+=1
    print(json.dumps({'path':name,'conflicts':conflicts},ensure_ascii=False))
