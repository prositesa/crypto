"""Metadata-only original row mapping preview; no producer execution."""
import collections
import json
from pathlib import Path

CACHE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
old=json.loads((CACHE/'h4-execution/obligations/phase4-closure-proposed/overlay.json').read_text(encoding='utf-8'))
cur=json.loads((CACHE/'h4-execution/acceptance/first1005.json').read_text(encoding='utf-8'))
byid={r['id']:r for r in cur['kill_table']}
def key(row):
    targets=row.get('targets')
    if targets: return tuple(sorted((t['path'],t['mutant_sha256']) for t in targets))
    return ((row['path'],row['mutant_sha256']),)
bykey={key(r):r for r in cur['kill_table']}
resolved=[]
missing=[]
for row in old['original_obligations']:
    names=[row.get('acceptance_entry'),row.get('accepted_canonical'),row.get('normalized_id')]
    if row['task']=='KR0': names.append('H4-KR0-'+row['original_id'])
    if row['task']=='KR12': names.append('H4-KR12-'+row['original_id'])
    if row['task'] in {'MV0','MV1'}: names.append('H4-'+row['task']+'-'+row['original_id'])
    hits=[n for n in names if n in byid]
    identity=row.get('target_identity')
    targetkey=tuple(sorted((t[0],t[-1]) for t in identity)) if identity else None
    if not hits and targetkey in bykey: hits=[bykey[targetkey]['id']]
    if hits:
        resolved.append((row['task'],row['original_id'],hits[0]))
    elif row['status']=='PRESERVED_DOCUMENTED_EQUIVALENCE_DISPOSITION':
        resolved.append((row['task'],row['original_id'],'EQUIVALENCE'))
    elif row['task']=='KR0' and row['original_id'] in {'K0-10','KR0R-9'}:
        resolved.append((row['task'],row['original_id'],'SUPERSEDED'))
    else:
        missing.append(row)
print('RESOLVED',len(resolved),'MISSING',len(missing))
print('MISSING_IDS',[(r['task'],r['original_id'],r.get('normalized_id'),r['status']) for r in missing])
print('RESOLVED_UNIQUE',len({r[2] for r in resolved if r[2] not in {'EQUIVALENCE','SUPERSEDED'}}))
print('TASK_COUNTS',collections.Counter(r[0] for r in resolved))
print('SPECIAL_MV_ACCEPTED',[r['id'] for r in cur['kill_table'] if 'M0-8' in r['id'] or 'M0_8' in r['id']])
if missing:
    print('FIRST_MISSING',json.dumps(missing[0],indent=2)[:6500])
