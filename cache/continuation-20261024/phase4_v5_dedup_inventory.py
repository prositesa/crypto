from pathlib import Path
from collections import defaultdict
import json
import hashlib
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
prior=defaultdict(list)
for label in ['OWN20-0431127','R10-0431127','R9-0431127','REMAINING-0431127','R9-041-BOUNDARY','SMALL-CONTRACTS-CEF','R11-57-CEF','R0-R8-169-CEF','R11-165-CEF']:
    p=base/'runs'/label/'results.json'
    for r in json.loads(p.read_bytes()).get('results',[]):
        prior[r['path'],r['mutant_sha256']].append({'pack':label,'id':r['id'],'status':r['status'],'primary_nodes':r['primary_nodes']})
groups=defaultdict(list)
planned=defaultdict(list)
for label in ['R0-R8-169-CEF','R11-165-CEF']:
    d=json.loads((base/'bundles'/label/'bundle.json').read_bytes())
    p=json.loads((base/'bundles'/label/'catalogue.json').read_bytes())
    for r in p['mutations']:
        planned[r['path'],d['prepared_ready_rows'][r['id']]['mutant_sha256']].append({'pack':label,'id':r['id'],'tests':r['tests']})
for name in ['extension-v5a','extension-v5b']:
    data=json.loads((base/'packs/r11-reviewed'/name/'catalogue.json').read_bytes())
    for r in data['mutations']:
        if r['status']=='READY':groups[r['path'],r['candidate_mutant_sha256']].append(r)
overlaps=[]
dupes=[]
for key,rs in groups.items():
    if key in prior:overlaps.append({'key':key,'new':[{'id':r['id'],'tests':r['tests'],'primary_nodes':r['primary_nodes']} for r in rs],'prior':prior[key]})
    if len(rs)>1:dupes.append({'key':key,'ids':[r['id'] for r in rs],'nodes':[r['primary_nodes'] for r in rs]})
print(json.dumps({'ready_rows':sum(map(len,groups.values())),'unique_payloads':len(groups),'prior_overlap_count':len(overlaps),'overlaps':overlaps,'duplicate_groups':dupes},indent=2),flush=True)
print('OTHER_PENDING_OVERLAP',json.dumps([{'key':k,'new':[r['id'] for r in rs],'planned':planned[k]} for k,rs in groups.items() if k in planned]))
