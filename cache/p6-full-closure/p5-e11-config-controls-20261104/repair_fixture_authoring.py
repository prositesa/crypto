from pathlib import Path
import json
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-e11-config-controls-20261104')
(out/'fixture-authoring-first-failure.json').write_bytes((json.dumps({'status':'PRESERVED STOP BEFORE CANDIDATE WRITE','script':'write_fixture_and_static.py first invocation','error':'ValueError: substring not found; target function is last in module, next-def delimiter absent','scope':'Original bytes preserved, no tracked mutation or test/import executed','repair':'End target source span at EOF when no subsequent top-level def exists'},indent=2)+'\n').encode('utf-8'))
p=out/'write_fixture_and_static.py';t=p.read_text(encoding='utf-8').replace('assert not p.exists();p.write_bytes(raw)','assert p.read_bytes()==raw if p.exists() else True\nif not p.exists():p.write_bytes(raw)').replace("end=t.index('\\n\\ndef ',start);before=t[start:end]","end=t.find('\\n\\ndef ',start);end=len(t) if end<0 else end;before=t[start:end]")
p.write_bytes(t.encode('utf-8'))
