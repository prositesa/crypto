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
assert sha((proposal/'source-review.json').read_bytes())=='43dd231bbb58125dabb527142ca07225e91693544f59b70e78a7208b66f66f3f'
for name,pin in {'host.py':'ac0a9fd3a7ba4ce607d1ce855babb41495fe0db4d919d65b39f026c3aa12915b','inner.py':'215b8b9846b7c86786399fe9aeabc9e2f35ed55828cc1847a359d16c3503e8ae'}.items():assert sha((proposal/name).read_bytes())==pin
pack=json.loads((proposal/'validation-catalogue.json').read_bytes())
assert len(pack['mutations'])==1
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
out=h4/'packs/baseline-reuse-validation'
out.mkdir()
for label,indexfile,expected in [('BASELINE-REUSE-VALIDATION','baseline-reuse-index.json','REUSED1_FRESH_BASELINES0_HARMLESS_SURVIVED1_RESTORED_PASS'),('BASELINE-REUSE-WRONG-PROFILE','baseline-reuse-index-wrong-profile.json','REFUSE_BEFORE_ANY_MUTATION_PROFILE499_IS_NOT_PINNED_GATE500')]:
    data=copy.deepcopy(pack)
    data['pack_id']=label
    catalogue=out/(label.lower()+'.json')
    catalogue.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
    bundle=h4/'bundles'/label
    subprocess.run([sys.executable,'-I',str(proposal/'host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(catalogue),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','harness-validation','--baseline-reuse-index',str(proposal/'reuse-r0'/indexfile)],check=True)
    raw=(bundle/'bundle.json').read_bytes()
    record={'status':'PREPARED_PENDING_SOURCE_PEER_RELEASE','label':label,'bundle_sha256':sha(raw),'expected':expected,'H4_credit':0}
    (bundle/'validation-expectation.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(record),flush=True)
