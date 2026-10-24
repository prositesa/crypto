from pathlib import Path
import json
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution/packs/r11-semantic-observation-v1')
for name in ['proposal.json','review.json']:
    d=json.loads((base/name).read_bytes())
    print(name,list(d))
    if name=='proposal.json':
        for k,v in d.items():
            if isinstance(v,list):
                print(k,len(v))
                if v:print('SAMPLE',json.dumps(v[0])[:6500])
    else:print(json.dumps(d)[:6500])
