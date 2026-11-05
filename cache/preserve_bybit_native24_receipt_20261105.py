from pathlib import Path
import json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');source=root/'.claude/worktrees/bybit-margin-facts/.cache/linux-gate/P5-BYBIT-MARGIN-NEW24-ARM/run-0001';out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104/native24-c689';out.mkdir(exist_ok=False)
proof={}
for name in ['summary.json','router-pytest-B.log']:
 data=(source/name).read_bytes();(out/name).write_bytes(data);proof[name]=hashlib.sha256(data).hexdigest()
summary=json.loads((out/'summary.json').read_text(encoding='utf-8'));router=summary.get('router',{})
(out/'receipt-pins.json').write_bytes(json.dumps({'original':str(source),'files':proof,'router':router,'copied_without_modification':True},indent=2).encode('utf-8'))
print(json.dumps({'saved':str(out),'pins':proof,'router':router},ensure_ascii=True))
