from pathlib import Path
from collections import deque
import json
import re
projects=Path('C:/Users/NSDAA/.claude/projects')
files=[]
for project in projects.glob('C--Users-NSDAA-CRYPTO*'):
    files.extend(project.glob('*.jsonl'))
latest=max(files,key=lambda p:p.stat().st_mtime)
print('LATEST_CLAUDE', latest.name)
messages=[]
with latest.open(encoding='utf-8') as handle:
    tail=deque(handle,maxlen=450)
for line in tail:
    try:d=json.loads(line)
    except ValueError:continue
    m=d.get('message',{})
    if d.get('type')=='assistant' and m.get('role')=='assistant':
        parts=m.get('content',[])
        if isinstance(parts,str):t=parts
        else:t='\n'.join(p.get('text','') for p in parts if isinstance(p,dict) and p.get('type')=='text')
        if t.strip():messages.append(t)
for text in messages[-3:]:
    text=re.sub(r'[A-Za-z0-9_+/=.-]{48,}', '[LONG_TOKEN_REDACTED]',text)
    print(text[-3500:])
root=Path('C:/Users/NSDAA/CRYPTO')
for name in ['docs/spec/master-prompt.md','docs/spec/readme-answers.md']:
    lines=(root/name).read_text(encoding='utf-8').splitlines()
    print('SPEC',name)
    if 'master' in name:
        for i,line in enumerate(lines):
            if '84.' in line or '85.' in line or ('phase' in line.lower() and '4' in line):print(i+1,line)
    else:
        for i,line in enumerate(lines):
            if i>len(lines)-180:print(i+1,line)
