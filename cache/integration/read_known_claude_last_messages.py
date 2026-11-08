from pathlib import Path
import datetime
import json
import re

root=Path('C:/Users/NSDAA/.claude/projects');sid='85437152-55c0-479b-ac80-6607b16cd72c';files=[]
for directory in root.glob('C--Users-NSDAA-CRYPTO*'):
    if directory.is_dir():
        target=directory/(sid+'.jsonl')
        if target.is_file():files.append(target)
assert files,'Known Claude task session not found; no broader transcript scan performed'
target=max(files,key=lambda p:p.stat().st_mtime)
with target.open('rb') as stream:
    stream.seek(max(0,target.stat().st_size-1_000_000));data=stream.read()
messages=[]
for line in data.splitlines():
    try:record=json.loads(line)
    except (ValueError,UnicodeDecodeError):continue
    message=record.get('message',{})
    if record.get('type')=='assistant' and message.get('role')=='assistant':
        blocks=[b.get('text','') for b in message.get('content',[]) if isinstance(b,dict) and b.get('type')=='text']
        if blocks:messages.append({'timestamp':record.get('timestamp'),'text':'\n'.join(blocks)})
print('KNOWN_TASK_LAST_MESSAGES_ONLY',datetime.datetime.fromtimestamp(target.stat().st_mtime,datetime.UTC).isoformat())
for message in messages[-3:]:
    value=message['text']
    value=re.sub(r'[A-Za-z0-9_./+=-]{40,}','[long token redacted]',value)
    value='\n'.join('[sensitive-keyword line redacted]' if re.search(r'(?i)password|api[_ -]?key|authorization:|secret|bearer ',line) else line for line in value.splitlines())
    print(json.dumps({'timestamp':message['timestamp'],'text':value[-2200:]},ensure_ascii=False))
