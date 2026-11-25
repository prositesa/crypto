import json
from pathlib import Path

path=Path('C:/Users/NSDAA/.codex/sessions/2026/11/24/rollout-2026-11-24T05-27-26-01a20b61-2815-7c51-a5d5-1665b95fbec3.jsonl')
size=path.stat().st_size
limit=4*1024*1024
with path.open('rb') as stream:
    start=max(0,size-limit)
    stream.seek(start)
    if start:stream.readline()
    chunk=stream.read(limit)
found=[]
for line in chunk.splitlines():
    try:row=json.loads(line)
    except (ValueError,UnicodeError):continue
    if row.get('type')!='response_item':continue
    item=row.get('payload',{})
    if item.get('type')!='message' or item.get('role')!='assistant':continue
    for content in item.get('content',[]):
        if content.get('type')!='output_text':continue
        text=content.get('text','')
        for token in ('31bd616d','24e56215'):
            at=text.find(token)
            if at>=0:found.append({'recorded':row.get('timestamp'),'token':token,'public_output_excerpt':text[max(0,at-700):at+1000]})
print(json.dumps({'bytes_bounded':limit,'file_size':size,'only_public_assistant_output':True,'matches':found[-12:]},ensure_ascii=True))
