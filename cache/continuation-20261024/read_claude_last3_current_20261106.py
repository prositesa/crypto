from pathlib import Path
import json,re
p=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO--claude-worktrees-project-status-remaining-dd262f/85437152-55c0-479b-ac80-6607b16cd72c.jsonl')
size=p.stat().st_size
with p.open('rb') as f:
 start=max(0,size-2*1024*1024);f.seek(start);lines=f.read().splitlines()
 if start:lines=lines[1:]
out=[]
for line in reversed(lines):
 try:d=json.loads(line)
 except (ValueError,UnicodeDecodeError):continue
 if d.get('type')!='assistant':continue
 m=d.get('message',{});items=m.get('content',[])
 text='\n'.join(x.get('text','') for x in items if isinstance(x,dict) and x.get('type')=='text').strip()
 if not text:continue
 text=re.sub(r'[A-Za-z0-9_+/=-]{48,}','[REDACTED_LONG_TOKEN]',text)
 out.append({'time':d.get('timestamp'),'assistant_text':text[-1700:]})
 if len(out)==3:break
print(json.dumps(list(reversed(out)),ensure_ascii=False,indent=2))
