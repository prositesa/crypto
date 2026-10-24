from pathlib import Path
import json
import sys
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
p=base/sys.argv[1]
d=json.loads(p.read_bytes())
if len(sys.argv)==2:
    print(json.dumps({k:({'keys':len(v),'first_keys':list(v)[:12]} if isinstance(v,dict) else {'length':len(v),'first_type':type(v[0]).__name__ if v else ''} if isinstance(v,list) else v) for k,v in d.items()},indent=2))
else:
    v=d[sys.argv[2]]
    if len(sys.argv)>3 and isinstance(v,list):v=v[int(sys.argv[3])]
    print(json.dumps(v,indent=2))
