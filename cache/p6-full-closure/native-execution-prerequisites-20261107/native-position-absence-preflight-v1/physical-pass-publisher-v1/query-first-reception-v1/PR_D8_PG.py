import json
import subprocess
from pathlib import Path
Q=Path(__file__).parent;gh='C:/Program Files/GitHub CLI/gh.exe'
r=json.loads(subprocess.check_output([gh,'pr','view','156','--repo','prositesa/crypto','--json','body,headRefOid']).decode('utf-8'))
assert r['headRefOid']=='d8a8e56a667c3c2a37e539f5a10adb89903d694c'
body=r['body'].replace('\r\n','\n');old='a fresh current `d8a8e56a6` default pre-gate is running.';assert old in body
body=body.replace(old,'the fresh current `d8a8e56a6` default pre-gate is **STATIC GREEN**, with clean unchanged HEAD/tree/index/tool/plan inputs and all 159 affected-owner paths printed.')
p=Q/'PR_BODY_d8_PG.md';p.write_text(body,encoding='utf-8');subprocess.run([gh,'pr','edit','156','--repo','prositesa/crypto','--body-file',str(p)],check=True)
print('Recorded exactcurrentd8PGgreen; nativefailed1+unrun7 stillRootUIDheld')
