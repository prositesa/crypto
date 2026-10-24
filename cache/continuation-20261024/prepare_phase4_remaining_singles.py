from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
folder=h4/'packs/r11-reviewed/holds-resolution-v2'
assert sha((folder/'review.json').read_bytes())=='0b1b7d47fdefb00648b32fcba641f6937eb4ddf677da6dc29d7f0402a2813e3c'
assert sha((folder/'catalogue-single-proposed.json').read_bytes())=='cc38cdc435d5d13b1914be8bcb3923f06641edee72dab8817f8b66c959bafd4f'
pack=copy.deepcopy(json.loads((folder/'catalogue-single-proposed.json').read_bytes()))
assert len(pack['mutations'])==10
for row in pack['mutations']:
    if row['status']=='BLOCKED':
        assert row['id']=='H4-R11-H5A-M5'
        row.update(status='READY',native_observation_only=True,disposition='OBSERVATION_ONLY exact current authority scope; structural list.index ValueError is not automatically a kill. Preserve the original actual outcome and require independent causal review. '+row['disposition'])
        row['recheck_restored']=True
originals=json.loads((h4/'packs/r11-reviewed/extension-v4b/catalogue.json').read_bytes())
row=copy.deepcopy(next(r for r in originals['mutations'] if r['id']=='H4-R11-C6-M19'))
assert row['status']=='BLOCKED'
row.update(status='READY',native_observation_only=True,recheck_restored=True,disposition='OBSERVATION_ONLY original exact valid anchor and unchanged original named wiring preview. No source review establishes a deciding injected-source difference. Actual native trial determines survival; no static kill is invented. If it survives, add a meaningful real injected-source witness under H4 survivor rule rather than predeclare equivalence or never execute.')
pack['mutations'].append(row)
pack['pack_id']='R11-SINGLES-11-CEF'
assert len(pack['mutations'])==11
out=h4/'packs/r11-singles-11-cef'
out.mkdir()
(out/'catalogue.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
bundle=h4/'bundles/R11-SINGLES-11-CEF'
subprocess.run([sys.executable,'-I',str(h4/'harness-v3-proposal/host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(out/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4','--baseline-reuse-index',str(h4/'harness-v3-proposal/reuse-r0-r11/baseline-reuse-index.json')],check=True)
record={'status':'PREPARED_NOT_RELEASED_PENDING_PEER_SOURCE_REVIEW','label':'R11-SINGLES-11-CEF','bundle_sha256':sha((bundle/'bundle.json').read_bytes()),'ready_mapped_strict_proposals':9,'observations_not_automatic_kill_promotions':['H4-R11-H5A-M5','H4-R11-C6-M19'],'H4_full_acceptance':False,'phase_acceptance':False}
(out/'preparation.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
