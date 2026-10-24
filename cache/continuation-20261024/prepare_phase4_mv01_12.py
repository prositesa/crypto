from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');h4=root/'.cache/continuation-20261024/h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
proposal=h4/'packs/mv01-proposal'
assert sha((proposal/'review.json').read_bytes())=='78eb03e255311a323f9fc728d4c9489c9596f305968e74eeec94adfe79bf193b'
raw=(proposal/'catalogue.json').read_bytes();assert sha(raw)=='bad3cf6b7ef016824e6b25ebc89cabfe9b8971b956b4f310d7daf2f72165ff88'
pack=json.loads(raw);pack['mutations']=[copy.deepcopy(r) for r in pack['mutations'] if r['status']=='READY'];assert len(pack['mutations'])==12
pack['pack_id']='MV01-12-CEF'
for r in pack['mutations']:r['recheck_restored']=True
out=h4/'packs/mv01-12-cef';out.mkdir();(out/'catalogue.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
bundle=h4/'bundles/MV01-12-CEF';assert not bundle.exists()
subprocess.run([sys.executable,'-I',str(h4/'harness-v2-scratch-only/host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(out/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4'],check=True)
raw=(bundle/'bundle.json').read_bytes();data=json.loads(raw)
accepted=json.loads((h4/'acceptance/first753.json').read_bytes())
overlaps=[]
for r in pack['mutations']:
    pin=data['prepared_ready_rows'][r['id']]['mutant_sha256']
    for prior in accepted['kill_table']:
        if 'targets' not in prior and (prior['path'],prior['mutant_sha256'])==(r['path'],pin):
            assert not set(r['primary_nodes'])<=set(prior['primary_nodes'])
            overlaps.append({'id':r['id'],'prior':prior['id'],'extra_unique_credit':0})
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':12,'root_source_review':'Root read exact12 current scoped payloads and original/amendment mappings: original guardsite, totalvenue/sizefields, Bybitprovider-preservingKraken, actualVENUE_READStrade/order insertion, ONLYAR-MV-INDEPblock, perinstrument/reference/intentID/rule/account boundaries. Every selected current original named test must actually fail, with pristine/restored GREEN. Two declared semantic API cases stay rawINFRA for later exact qualification. Source_text only native scanner/metadata targets, no arbitrary compile/import exemption. Four amended absent source creates explicitly excluded pending distinct validated driver. Oldhistoricalkill receipts donate0.','source_review_sha256':sha((proposal/'review.json').read_bytes()),'global_samepayload_newwitnesses':overlaps,'H4_full_acceptance':False,'phase_acceptance':False}
(bundle/'root-frozen-review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'MV01-12-CEF','bundle_sha256':sha(raw),'rows':12,'overlaps':overlaps}),flush=True)
