from pathlib import Path
import json
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution/packs/r11-reviewed')
d=json.loads((base/'holds-resolution-v2/catalogue-single-proposed.json').read_bytes())
print('KEYS',list(d))
for r in d['mutations']:
    print(json.dumps({k:r[k] for k in ['id','status','path','application','tests','primary_nodes','disposition'] if k in r})[:3500])
held=json.loads((base/'holds-resolution-v1/remaining64.json').read_bytes())
print('HELD_KEYS',list(held))
for r in held.get('rows',[]):
    if 'UNISOLATED' in json.dumps(r).upper():print('UNISOLATED',json.dumps(r)[:6500])
