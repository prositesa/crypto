from pathlib import Path
import hashlib
import json
import re
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
refs={'PR142':'cc4451e7e879900a71b7a8cefab1e1e35c1c1189','trial':'07681a1ce','PR48':'47f53d8a31fb4bccc402ea5a6c7f13c7343f5392'}
files=['tests/unit/deploy/test_brain_clock_daemon_relay.py','tests/unit/deploy/test_brain_status_cancel_native.py']
names=['brain_spawn_helper.py','brain_root_policy.py','brain_account_homes.py']
def blob(ref,path):
    return subprocess.check_output(['git','show',f'{ref}:{path}'],cwd=r)
rows=[]
for label,ref in refs.items():
    if label=='PR48':continue
    for p in files:
        for i,line in enumerate(blob(ref,p).decode('utf-8').splitlines(),1):
            for name in names:
                if '"'+name+'":' in line:
                    old=re.search(r'"([0-9a-f]{64})"',line)[1]
                    actual=hashlib.sha256(blob(ref,'deploy/router/'+name)).hexdigest()
                    rows.append({'ref':label,'file':p,'line':i,'source':'deploy/router/'+name,'literal':old,'actual':actual,'stale':old!=actual})
deciders='src/trader_safebox/attestd/data/deciders.toml'
assert blob(refs['trial'],deciders)==blob(refs['PR48'],deciders)
result={'rows':rows,'trial_deciders_equal_PR48':True,'deciders_sha256':hashlib.sha256(blob(refs['trial'],deciders)).hexdigest(),'scope':'Git object source-only measurements; no native or acceptance'}
p=r/'.cache/integration/p6-foundation-train-20261107/ROOT_REMAINING_PIN_CAUSE.json'
p.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
