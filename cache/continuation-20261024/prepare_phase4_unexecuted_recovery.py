from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
proposal=h4/'harness-v3-proposal'
sha=lambda b:hashlib.sha256(b).hexdigest()
label=sys.argv[1]
assert label in {'R0-R8-175-SCRATCH','R11-165-SCRATCH'}
old_label='R0-R8-169-CEF' if label.startswith('R0') else 'R11-165-CEF'
old=h4/'bundles'/old_label
data=json.loads((old/'bundle.json').read_bytes())
pack=copy.deepcopy(json.loads((old/'catalogue.json').read_bytes()))
if label.startswith('R0'):
    folder=h4/'packs/r0-r8-reviewed/holds-resolution-v1'
    assert sha((folder/'review.json').read_bytes())=='092e58135dc02de28d257778dbea07c6ec1384b74f3b8483128d1ca4add7e2a6'
    candidates=folder/'catalogue-sensitive8-proposed.json'
    assert sha(candidates.read_bytes())=='c1d627fc5d56bd3ebb6e0077d62b61351e81c15a7bb741230479e40af8cdd779'
    extra=[r for r in json.loads(candidates.read_bytes())['mutations'] if r['status']=='READY']
    assert len(extra)==6
    pack['mutations'].extend(copy.deepcopy(extra))
    assert len(pack['mutations'])==175
else:assert len(pack['mutations'])==165
assert not json.loads((h4/'runs'/old_label/'results.json').read_bytes())['results']
pack['pack_id']=label
out=h4/'packs'/label.lower()
out.mkdir()
catalogue=out/'catalogue.json'
catalogue.write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
bundle=h4/'bundles'/label
subprocess.run([sys.executable,'-I',str(proposal/'host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(catalogue),'--bundle-dir',str(bundle),'--image-id',data['image_id'],'--purpose','h4','--baseline-reuse-index',str(proposal/'reuse-r0-r11/baseline-reuse-index.json')],check=True)
new=json.loads((bundle/'bundle.json').read_bytes())
for ident,item in data['prepared_ready_rows'].items():assert new['prepared_ready_rows'][ident]==item
record={'status':'PREPARED_NOT_RELEASED_PENDING_V3_CAUSAL_VALIDATION','label':label,'bundle_sha256':sha((bundle/'bundle.json').read_bytes()),'ready_rows':len(new['prepared_ready_rows']),'previous_original_mutants_executed':0,'H4_full_acceptance':False,'phase_acceptance':False}
(out/'preparation.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
