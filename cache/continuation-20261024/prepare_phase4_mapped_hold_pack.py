from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
folder=h4/'packs/r11-reviewed/holds-resolution-v1'
assert sha((folder/'review.json').read_bytes())=='dcee39630a5ea7bebd6620ebe3ce9c0ad40957f2e5df6dede15e47a500c8d873'
assert sha((folder/'catalogue.json').read_bytes())=='7026e7cfcee93105d159e43a32b3e458dac2516f9ede988e3b64ef8a71892b2d'
pack=json.loads((folder/'catalogue.json').read_bytes())
pack['mutations']=[copy.deepcopy(r) for r in pack['mutations'] if r['status']=='READY']
assert {r['id'] for r in pack['mutations']}=={'H4-R11-RV-P-CONFIGURED-CLUSTERS','H4-R11-RV-P-CONFIGURED-TERMS'}
proposals=json.loads((folder/'three-mapping-proposals.json').read_bytes())
for p in proposals['rows']:
    if p['id'] not in {r['id'] for r in pack['mutations']}:continue
    for field in ['raw_log_path']:
        assert sha(Path(p['mapping'][field]).read_bytes())==p['mapping']['raw_log_sha256']
    for field in ['historical_test_path','current_test_path']:
        assert sha(Path(p['mapping'][field]).read_bytes())==p['mapping']['current_and_historical_test_module_sha256']
for row in pack['mutations']:
    row['recheck_restored']=True
pack['pack_id']='R11-HOLDS-READY'
out=h4/'packs/r11-holds-ready'
out.mkdir()
(out/'catalogue.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
bundle=h4/'bundles/R11-HOLDS-READY'
subprocess.run([sys.executable,'-I',str(h4/'harness-v2-scratch-only/host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(out/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4'],check=True)
raw=(bundle/'bundle.json').read_bytes()
release={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':reference['source_head'],'ready_rows':2,
    'root_source_review':'The two empty metadata primary lists recovered from original actual native failure logs e20136ba/708ad72a and byte-exact original/current test_portfolio8548d6d3. Root read unchanged current graph/configured terms fixtures and independent metric assertions, verified retained log/current/historical source pins. Original complete producer payloads preserved; book-constant third case stays semantic hold and excluded. Fresh baseline, actual designated assertion cause and restored rechecks required. No historical result donated.',
    'scratch_validation_bundle_sha256':'436da949be4fe1ed364e472fc4be6d36b6eaf3393d1e6f69b5941689b8819d15','H4_full_acceptance':False,'phase_acceptance':False}
(bundle/'root-frozen-review.json').write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'bundle_sha256':sha(raw),'ready':2,'H4acceptance':False}),flush=True)
