from pathlib import Path
import json
p=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution/packs/mv01-proposal/catalogue.json')
d=json.loads(p.read_bytes())
for r in d['mutations']:
    if r['status']=='READY':print(json.dumps({k:r[k] for k in ['id','path','target_kind','application','primary_nodes']},indent=2))
