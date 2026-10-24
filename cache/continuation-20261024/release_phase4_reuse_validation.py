from pathlib import Path
import hashlib
import json
h4=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
peer=h4/'harness-v3-proposal/mv14-source-review.json'
assert sha(peer.read_bytes())=='4cbb5f88a6f6e0de84bc17a496a6e53ce1c75e5376ee6a4b6136686b49dbe352'
for label,pin in [('BASELINE-REUSE-VALIDATION','705796e00359ace0fa36532e22f12ba13f0be74228a3c65c6cf5bd6c764894b5'),('BASELINE-REUSE-WRONG-PROFILE','60184bbc9471de997cce211d45cf7bb540c3cf6750cd1685fa17f7f972addd40')]:
    bundle=h4/'bundles'/label
    raw=(bundle/'bundle.json').read_bytes()
    assert sha(raw)==pin
    data=json.loads(raw)
    for name,p in data['harness_sha256'].items():assert sha((bundle/name).read_bytes())==p
    r={'release':'BOUNDED_H4_PACK','bundle_sha256':pin,'source_head':data['source_head'],'ready_rows':1,'root_source_review':'Root read exact frozen v3 opt-in reuse delta; old classifier/host execute/resource policy unchanged, scratch function equals independently validated one-line variant. Same-source/runtime/image/lock/environment/origins/target/raw XML/gate/request/profile and restoration pins required. Prior PIDs explicitly reused not fresh; wrong declared499 profile must be rejected before any mutation. Harmless comment AST unchanged, no actual old fault replay. Native validation zero H4 credit.','peer_source_review_sha256':sha(peer.read_bytes()),'H4_credit':0,'H4_full_acceptance':False,'phase_acceptance':False}
    out=bundle/'root-frozen-review.json'
    assert not out.exists()
    out.write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print('RELEASED_TWO_BOUNDED_ZERO_CREDIT_NATIVE_CONTROLS',flush=True)
