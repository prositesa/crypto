from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO');cache=root/'.cache/continuation-20261024';h4=cache/'h4-execution'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
peer=h4/'packs/kr12-14-0691/mv14-source-review.json'
assert sha(peer)=='01e8262c29070164f9ee26add945c1469ca9ca700dd3015aa45d47719ce87716'
bundle=h4/'bundles/KR12-14-0691';pin='7cd7ea4b1179dbb4c86318db5e581127488ae3d3054b3665c686850cbb8069ad'
assert sha(bundle/'bundle.json')==pin
assert sha(bundle/'catalogue.json')=='377683c15b006de2d47cf250881028c12be3cd2fc2634e707fbf3c6898fbebd3'
assert sha(h4/'acceptance/first991.json')=='67e66c4f469155bb7fdd697e2c022158ce4f64b65369344da7c13a294cd8bfce'
proposal=json.loads((h4/'packs/kr12-14-0691/root-frozen-review-proposal.json').read_bytes())
for name,digest in proposal['harness_sha256'].items():assert sha(bundle/name)==digest,name
archive=cache/'linux-archives/KR12-FOCUSED-0691ca070'
manifest=json.loads((archive/'manifest.json').read_bytes());assert manifest['head']=='0691ca07073a2114187176a2ccfba76153e4f2e1' and len(manifest['files'])==1260
for name,digest in manifest['files'].items():assert sha(archive/'source'/name)==digest,name
native=json.loads((archive/'KR12-FOCUSED-NATIVE/result.json').read_bytes())
assert native['exit']==0 and native['source_unchanged'] and native['log_sha256']=='fd8faa10df847dec926195e5a03ede4cc02e0c66eae97e97b92b407217479c7c'
target=bundle/'root-frozen-review.json';assert not target.exists()
review={'release':'BOUNDED_H4_PACK','reviewer':'root','bundle_sha256':pin,'source_head':manifest['head'],
 'peer_review_sha256':sha(peer),'native_baseline':'84 PASS; zero failures/skips; exact1260 restored',
 'root_read':'All14 scoped financial replacements and named native oracles reviewed, including finite400-digit wrong-R validity and local nontrapping reciprocal fault.',
 'first991_duplicates':0,'original_obligations':14,'own20_extra':0,'fresh_credit_before_execution':0,'phase_acceptance':False,
 'preserve_old_bad_alias_proposals_zero_credit':True,'require_actual_assertion_cause_imports_private_full_restore':True}
target.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
wrapper=cache/'run_phase4_recovery_pack.py';text=wrapper.read_text(encoding='utf-8')
old="'INDEP02-NATIVE-MAPPING-V2'}";new="'INDEP02-NATIVE-MAPPING-V2','KR12-14-0691'}"
assert text.count(old)==1 and new not in text
backup=cache/'run_phase4_recovery_pack.before-kr12.py';assert not backup.exists();backup.write_bytes(wrapper.read_bytes())
wrapper.write_text(text.replace(old,new,1),encoding='utf-8',newline='\n')
print(json.dumps({'released':str(target),'sha256':sha(target),'bundle_sha256':pin,'phase_acceptance':False}),flush=True)
