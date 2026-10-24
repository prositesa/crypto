from pathlib import Path
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
driver=h4/'harness-composite-proposal'
sha=lambda b:hashlib.sha256(b).hexdigest()
peer=driver/'mv14-runtime-review.json'
assert sha(peer.read_bytes())=='6b87a8c448fa18afb74694473654e17a631f27a32bfe754c458050f42867a96e'
catalogue=h4/'packs/r11-reviewed/holds-resolution-v2/catalogue-composite-proposed.json'
assert sha(catalogue.read_bytes())=='7f917d389714b672b70bba98111fa11ad55de400a91c4a843ea212cfbedb6b30'
mapping=json.loads((driver/'composite8-static-map-review.json').read_bytes())
assert mapping['sha256']==sha(catalogue.read_bytes()) and len(mapping['rows'])==8
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
bundle=h4/'bundles/R11-COMPOSITE-8-CEF'
assert not bundle.exists()
subprocess.run([sys.executable,'-I',str(driver/'host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(catalogue),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4'],check=True)
raw=(bundle/'bundle.json').read_bytes()
data=json.loads(raw)
assert len(data['prepared_ready_rows'])==8
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':8,'root_source_review':'Root read full complete two-target lifecycle and independently peer-validated actual harmless/pristine/restored native controls, both imports and full1257 restore. Wrong second base pin actually refused before output or native. Execute each of eight exact original complete two-file faults once, with original selectors. Legacy half-fault execution never accepted. Strict assertion classifier unchanged; no semantic exception acceptance implied. All aggregate mapping pins retained.','peer_native_controls_sha256':sha(peer.read_bytes()),'complete_mapping_sha256':sha(catalogue.read_bytes()),'H4_full_acceptance':False,'phase_acceptance':False}
(bundle/'root-frozen-review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'R11-COMPOSITE-8-CEF','bundle_sha256':sha(raw),'rows':8}),flush=True)
