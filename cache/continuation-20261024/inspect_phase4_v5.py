from pathlib import Path
import json
import hashlib
from collections import Counter
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
for name in ['extension-v5a','extension-v5b']:
    p=base/'packs/r11-reviewed'/name
    print('FILES',name,[q.name for q in p.iterdir()])
    d=json.loads((p/'catalogue.json').read_bytes())
    print('CATALOGUE',name,list(d),len(d['mutations']),Counter(r['status'] for r in d['mutations']))
    for q in ['review.json','pack-finalization.json','same-edit-aliases.json']:
        path=p/q
        if path.exists():print(q,path.read_text(encoding='utf-8')[:6500])
    print('SAMPLE',json.dumps(d['mutations'][0])[:4000])
    print('READY_PATHS',Counter(r['path'] for r in d['mutations'] if r['status']=='READY'))
    print('PEER_ARGS',d.get('source_head'),d.get('source_manifest_sha256'))
print('PREPARE_REMAINDER')
p=base.parent/'prepare_h4_next_ready.py'
s=p.read_text(encoding='utf-8').splitlines()
print('\n'.join(s[70:]))
print('PLANS')
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p4-design/PLAN.md')
ls=p.read_text(encoding='utf-8').splitlines()
print('\n'.join(f'{i+1}: {ls[i]}' for i in range(1382,1459)))
