from pathlib import Path
import json
root=Path('C:/Users/NSDAA/CRYPTO')
p=root/'.cache/continuation-20261024/h4-execution/obligations/current-inventory.json'
d=json.loads(p.read_bytes())
for k in ['scope','source_distinctions','priority_next_tasks','unknown_authority_or_scope_boundaries','H4_gate_authority','snapshot_limit']:
    print(k,json.dumps(d[k])[:9500])
for k in ['obligations','preserved_original_task_tables']:
    v=d[k]
    if isinstance(v,dict):
        for name,value in v.items():print(k,name,json.dumps(value)[:2500])
    else:
        for value in v:print(k,json.dumps(value)[:2500])
ls=(root/'.cache/ROADMAP.md').read_text(encoding='utf-8').splitlines()
print('ROADMAP','\n'.join(ls[:140]))
print('HELPERS')
p=root/'.cache/continuation-20261024'
for f in p.iterdir():
    if f.is_file() and any(key in f.name for key in ['arm','scope','thorough','exit','pin','gate']):print(f.name)
