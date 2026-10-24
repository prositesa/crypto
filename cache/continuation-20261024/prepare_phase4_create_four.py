from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');h4=root/'.cache/continuation-20261024/h4-execution';driver=h4/'harness-create-proposal'
sha=lambda b:hashlib.sha256(b).hexdigest()
peer=h4/'packs/create-source-validation/handoff-runtime-review.json';assert sha(peer.read_bytes())=='a0534d7c54e7e50258cb698d21f6e791160055ec69bc47b89b20c5fe39956245'
source_review=json.loads((driver/'source-review.json').read_bytes())
original=driver/'m08-four-spellings-proposed.json';assert sha(original.read_bytes())==source_review['artifacts'][original.name]
pack=json.loads(original.read_bytes());assert len(pack['mutations'])==4
pack=copy.deepcopy(pack);pack['pack_id']='MV0-M08-FOUR-SPELLINGS-CEF'
for r in pack['mutations']:
    assert r['status']=='BLOCKED' and r['path']=='src/trader_domain/scratch_mv0.py'
    r['status']='READY';r['disposition']='Root independently reviewed exact original/amended syntax-valid enum/string/alias/match branch; validated complete source-create/native scanner controls permit first actual trial only.'
out=h4/'packs/mv0-m08-four-spellings-cef';out.mkdir();(out/'catalogue.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes());archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY';bundle=h4/'bundles/MV0-M08-FOUR-SPELLINGS-CEF'
subprocess.run([sys.executable,'-I',str(driver/'host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(out/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4'],check=True)
raw=(bundle/'bundle.json').read_bytes();data=json.loads(raw)
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':4,'root_source_review':'Only original/amended M0-8 four exact source spellings in declared previously absent scratch source. Original frozen native test scans fullprivate source tree and must assert exact unguarded branch. No scratch imports, original test/forbiddenmodule rules unchanged. Harmless+wrongexistingpin controls actually validated, independent peer a053. Every original/mutant/restored child pins absence or fullactualSRC_CODE membership/AST/bytehash plus full1257source restoration. At most4 distinct payloads, no H4-ownnew20 credit.','native_controls_peer_sha256':sha(peer.read_bytes()),'H4_full_acceptance':False,'phase_acceptance':False}
(bundle/'root-frozen-review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'MV0-M08-FOUR-SPELLINGS-CEF','bundle_sha256':sha(raw),'rows':4,'sealed_sources':[r['application']['new'] for r in pack['mutations']]}),flush=True)
