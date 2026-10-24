from pathlib import Path
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
proposal=h4/'harness-composite-proposal'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((proposal/'source-review.json').read_bytes())=='b0fc991e3324050888b7262f5de404aced41d1983ad43b8a55fe0d3f6b31af91'
peer=proposal/'mv14-source-review.json'
assert sha(peer.read_bytes())=='67bf3f645e2b71349ec7cdba9ee4caae2f127052a5a7a78e4da16aba3065be61'
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
out=h4/'packs/composite-harmless-validation'
out.mkdir()
def command(catalogue,bundle):return [sys.executable,'-I',str(proposal/'host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(proposal/catalogue),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','harness-validation']
bad=h4/'bundles/COMPOSITE-WRONG-SECOND-PIN'
assert not bad.exists()
r=subprocess.run(command('control-wrong-second-pin.json',bad),capture_output=True,text=True,encoding='utf-8',errors='replace')
(out/'wrong-second-pin-prepare.log').write_text(r.stdout+r.stderr,encoding='utf-8')
assert r.returncode!=0 and 'wrong target source pin' in r.stderr and 'risk_verify.py' in r.stderr and not bad.exists()
negative={'status':'EXPECTED_PREPARE_REFUSAL_BEFORE_OUTPUT_OR_DOCKER','exit':r.returncode,'log_sha256':sha((out/'wrong-second-pin-prepare.log').read_bytes()),'second_target':'src/trader_domain/risk_verify.py','output_created':False,'native_tests_executed':0,'H4_credit':0}
(out/'wrong-second-pin-refusal.json').write_text(json.dumps(negative,indent=2)+'\n',encoding='utf-8')
bundle=h4/'bundles/COMPOSITE-HARMLESS-VALIDATION'
subprocess.run(command('control-harmless-two-comments.json',bundle),check=True)
raw=(bundle/'bundle.json').read_bytes()
data=json.loads(raw)
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':1,
 'root_source_review':'Root independently read composite validate_pack, host prepare/execute, inner complete-target baseline/application/journal/recovery/restore lifecycle and fresh two-target import/aggregate proof. Separate schema refuses legacy half-fault input. Both originals backed up and journal pinned before writes, both exact mutated modules imported before collection, classifier/resource/profile/assertion hook unchanged. Harmless comments retain two whole-module ASTs and one real evaluate/independent verify case; require pristine/harmless/restored green plus all two-target/full-source restores,0H4credit. Wrong second source pin actually refused during prepare before output/nativeexecution.',
 'peer_source_review_sha256':sha(peer.read_bytes()),'wrong_second_pin_static_refusal_sha256':sha((out/'wrong-second-pin-refusal.json').read_bytes()),'H4_credit':0,'H4_full_acceptance':False,'phase_acceptance':False}
(bundle/'root-frozen-review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'COMPOSITE-HARMLESS-VALIDATION','bundle_sha256':sha(raw),'static_negative':negative,'H4_credit':0}),flush=True)
