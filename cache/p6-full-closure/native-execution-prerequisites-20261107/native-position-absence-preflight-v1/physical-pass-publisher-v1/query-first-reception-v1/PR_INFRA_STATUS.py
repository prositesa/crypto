import json
import subprocess
from pathlib import Path
Q=Path(__file__).parent;gh='C:/Program Files/GitHub CLI/gh.exe'
r=json.loads(subprocess.check_output([gh,'pr','view','156','--repo','prositesa/crypto','--json','body,headRefOid']).decode('utf-8'))
assert r['headRefOid']=='84afc1a41e21d5a0c55ccf8dbf716ba1ff6a70a1'
body=r['body'].replace('\r\n','\n')
old='Current default pre-gate and official affected eight-case verification are pending.'
assert body.count(old)==1
body=body.replace(old,'Current clean default pre-gate is **STATIC GREEN** on exact `84afc1a41`, with unchanged source/tool/plan receipts and all 159 affected-owner paths printed. The official affected eight-case verification remains **UNRUN**: Root holds new Docker launches during the Docker Desktop infrastructure incident. No pytest result or product cause is inferred from that environment failure; previously completed clean receipts remain valid.')
p=Q/'PR_BODY_84_INFRA.md';p.write_text(body,encoding='utf-8')
subprocess.run([gh,'pr','edit','156','--repo','prositesa/crypto','--body-file',str(p)],check=True)
print('CurrentPRbody PGgreen/native8infrahold; sourceHEADunchanged')
