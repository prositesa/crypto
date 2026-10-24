from pathlib import Path
from collections import defaultdict
import copy
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
old=h4/'bundles/R0-R8-175-SCRATCH'
pack=copy.deepcopy(json.loads((old/'catalogue.json').read_bytes()))
folder=h4/'packs/r0-r8-reviewed/mapping-resolution-v2'
assert sha((folder/'kr4-independent-review.json').read_bytes())=='6dc57b4d6f92a0a18020af701c30c141d9ec553714067d2d6d96b9be6b1b5dce'
assert sha((folder/'catalogue24-proposed.json').read_bytes())=='78e9e7aacdb8087b17d1d4fb16e25de3a3b7574bdf5390dec9f0168dd1580391'
assert sha((folder/'observation7-proposed.json').read_bytes())=='186a577e37378fab520131e19931409e271061041c9399ed57a02009c69f9b9d'
for name in ['catalogue24-proposed.json','observation7-proposed.json']:
    d=json.loads((folder/name).read_bytes())
    extra=d['mutations'] if 'mutations' in d else d['rows']
    print('INPUT',name,'ROWS',len(extra),'STATUSES',{r['status'] for r in extra},flush=True)
    for r in extra:
        row=copy.deepcopy(r)
        if row['status']!='READY':
            row['native_observation_only']=True
            row['disposition']='NATIVE_OBSERVATION_ONLY_NO_EXCEPTION_POLICY_PROMOTION. '+row.get('disposition','Original semantic call result remains subject to independent raw cause review.')
        row['status']='READY'
        pack['mutations'].append(row)
assert len(pack['mutations'])==len({r['id'] for r in pack['mutations']})==206
assert not (h4/'runs/R0-R8-175-SCRATCH').exists()
assert not json.loads((h4/'runs/R0-R8-169-CEF/results.json').read_bytes())['results']
sys.path.insert(0,str(h4/'harness-v3-proposal'))
from common import changed_bytes
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
groups=defaultdict(list)
for r in pack['mutations']:
    raw=(archive/'source'/r['path']).read_bytes()
    changed=changed_bytes(raw,r)
    groups[r['path'],sha(changed)].append(r)
assert len(groups)==205
rows=[]
aliases=[]
for key,items in groups.items():
    row=copy.deepcopy(items[0])
    selectors=sorted({n for r in items for n in r['tests']})
    row['tests']=[n for n in selectors if not any(n!=p and n.startswith(p+'[') for p in selectors)]
    row['primary_nodes']=sorted({n for r in items for n in r['primary_nodes']})
    if len(items)>1:
        row['same_payload_original_aliases']=[{'id':r['id'],'origin':r['origin'],'tests':r['tests'],'primary_nodes':r['primary_nodes']} for r in items]
        aliases.append({'canonical':row['id'],'target_key':key,'originals':row['same_payload_original_aliases'],'extra_distinct_credit':0})
    rows.append(row)
assert len(aliases)==1 and {r['id'] for r in aliases[0]['originals']}=={'R2.R2-M4','R2.R2-M4b'}
label='R0-R8-205-ALL-CEF'
pack.update(pack_id=label,mutations=rows,original_obligations=206,aliases=aliases,source_eligibility_only=True,phase_acceptance=False)
out=h4/'packs/r0-r8-205-all-cef'
out.mkdir()
catalogue=out/'catalogue.json'
catalogue.write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
reference=json.loads((old/'bundle.json').read_bytes())
bundle=h4/'bundles'/label
subprocess.run([sys.executable,'-I',str(h4/'harness-v3-proposal/host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(catalogue),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4','--baseline-reuse-index',str(h4/'harness-v3-proposal/reuse-r0-r11/baseline-reuse-index.json')],check=True)
prior=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
data=json.loads((bundle/'bundle.json').read_bytes())
for ident,value in prior['prepared_ready_rows'].items():assert data['prepared_ready_rows'][ident]==value
record={'status':'PREPARED_ALL206_ORIGINALS_IN205_PHYSICAL_TRIALS_NOT_RELEASED','bundle_sha256':sha((bundle/'bundle.json').read_bytes()),'originals':206,'selected_trials':205,'original169payloads_unchanged':True,'duplicate_aliases':aliases,'old175_prepared_only_never_executed':True,'no_automatic_semantic_exception_credit':True,'phase_acceptance':False}
(out/'preparation.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
(old/'superseded-before-execution.json').write_text(json.dumps({'replaced_by':label,'reason':'Combine all still-unexecuted206 original obligations once, dedup physical canonical-json fault, preserve old169 and33GREEN baseline proof. Old175 was prepared only; no output/run exists.','new_bundle_sha256':record['bundle_sha256'],'executed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
