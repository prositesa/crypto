from pathlib import Path
import json
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution/packs/r0-r8-reviewed/holds-resolution-v1')
d=json.loads((base/'mapping24-obligations.json').read_bytes())
print('KEYS',list(d))
rows=d.get('rows',d.get('obligations',[]))
for r in rows:
    print(json.dumps({k:r[k] for k in ['id','path','application','tests','same_obligation_rationale']})[:2200])
