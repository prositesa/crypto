import hashlib
import json
from pathlib import Path
q=Path(__file__).parent
p=q/'FROZEN_NATIVE_SCOPE_PROPOSAL.json'
raw=p.read_bytes()
old=q/'FROZEN_NATIVE_SCOPE_PROPOSAL.original.json'
if old.exists():
    assert old.read_bytes()==raw or json.loads(raw)['current_pg'].get('path')
else:
    old.write_bytes(raw)
data=json.loads(raw)
log=q/'PREGATE_CLEAN_E1E.log'
assert hashlib.sha256(log.read_bytes()).hexdigest()==data['current_pg']['sha256']
data['current_pg']['path']=str(log)
data['prior_pg63086_path']=str(q/'PREGATE.log')
data['qualification']='Original clean38372 log retained separately; earlier63086 input-changed/unqualified log is also retained. No overwrite, no native rerun or PG repeat.'
p.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(data['current_pg'])
