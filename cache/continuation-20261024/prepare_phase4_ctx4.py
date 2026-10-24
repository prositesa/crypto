from pathlib import Path
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
pack=h4/'packs/kr1-ctx4-proposal'
assert sha((pack/'review.json').read_bytes())=='023119eabae1a80fbb3c0e09e46c0e3e444bd05e6a10bbbac439365efa40793c'
assert sha((pack/'catalogue.json').read_bytes())=='de289f44b12d9b0eff881b0744ef816dc3789d5d8de4a1c805024a8b8303bcd3'
peer=h4/'packs/scratch-parent-validation/mv14-runtime-review.json'
assert sha(peer.read_bytes())=='17336ae7452e138dced07a9ee7f29d9be295f5110bc2111950d797147f40a20c'
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
bundle=h4/'bundles/KR1-CTX4-CEF'
assert not bundle.exists()
subprocess.run([sys.executable,'-I',str(h4/'harness-v2-scratch-only/host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(pack/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4'],check=True)
raw=(bundle/'bundle.json').read_bytes();data=json.loads(raw)
assert len(data['prepared_ready_rows'])==4
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':4,'root_source_review':'Root read all four current functions and two original named context tests, exact unchanged CASE20 anchors/payloads and source pins. Valid financial inputs are constructed before deliberately tiny precision/trap context; scoped mutation reintroduces ambient rounding at negation/rate/OI-share/fee-bps multiplication. Historical decimal.Inexact traces are forecasts only. Execute four unexecuted current observations, no accepted16 replay. Strict classifier unchanged; exact actual nonassertion cause requires later narrow manual qualification, never generic financial-error credit.','independent_source_review_sha256':sha((pack/'review.json').read_bytes()),'validated_scratch_runtime_peer_sha256':sha(peer.read_bytes()),'H4_full_acceptance':False,'phase_acceptance':False}
(bundle/'root-frozen-review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'KR1-CTX4-CEF','bundle_sha256':sha(raw),'rows':4}),flush=True)
