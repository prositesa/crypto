from pathlib import Path
import hashlib
import json
h4=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
peer=h4/'packs/r11-reviewed/holds-resolution-v2/mv14-single-source-review.json'
assert sha(peer.read_bytes())=='13245d7bc2ca64d059989e07ef882ec203bd6783017b66799b4bd434724d3120'
bundle=h4/'bundles/R11-SINGLES-11-CEF'
raw=(bundle/'bundle.json').read_bytes()
assert sha(raw)=='94971e8794ad6c42635b7ac236ddd31dfa3860065fa322e5fbc4cf78cb34f585'
data=json.loads(raw)
for name,pin in data['harness_sha256'].items():assert sha((bundle/name).read_bytes())==pin
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':11,
 'root_source_review':'Root reviewed exact current guard-selection/pin order, family slippage min, dry_run reservation dispatch, independent-verifier result and current named data/limit/portfolio witnesses. Five current selector mappings expressly replace broken zero-test legacy selectors as current H4 witnesses; do not relabel history. H5A-M5 semantic/structural outcome and C6-M19 unchanged original potentially weak wiring witness are observation only; no inferred kill/survivor or automatic exception qualification. Native actual result decides whether a new survivor witness is needed. All actual source/tests/limits/profiles unchanged; no oldaccepted fault/witness replay.',
 'peer_source_review_sha256':sha(peer.read_bytes()),'v3_native_validation_peer_sha256':'f9a941b99a01d60f5cea44758ef92872027ea45e1f4a6023e599fe9a4b9a5c97','H4_full_acceptance':False,'phase_acceptance':False}
out=bundle/'root-frozen-review.json'
assert not out.exists()
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'R11-SINGLES-11-CEF','bundle_sha256':sha(raw),'ready':11}),flush=True)
