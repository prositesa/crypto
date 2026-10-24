from pathlib import Path
import hashlib
import json
h4=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
bundle=h4/'bundles/R0-R8-205-ALL-CEF'
raw=(bundle/'bundle.json').read_bytes()
assert sha(raw)=='f983e4d1e29f5711fc9ec9554609006cb939ca1bf1afad1cad3715ca0dae1f7b'
data=json.loads(raw)
pack=json.loads((bundle/'catalogue.json').read_bytes())
assert len(pack['mutations'])==205 and pack['original_obligations']==206
for name,pin in data['harness_sha256'].items():assert sha((bundle/name).read_bytes())==pin
reviews={
 'harness-v3-proposal/mv14-runtime-review.json':'f9a941b99a01d60f5cea44758ef92872027ea45e1f4a6023e599fe9a4b9a5c97',
 'packs/r0-r8-reviewed/holds-resolution-v1/mv14-source-assembly-review.json':'fdbae82afc65e7838286443834bd0f5c7132d47423a75f2cfdae8e87acd56dee',
 'packs/r0-r8-reviewed/mapping-resolution-v2/kr4-independent-review.json':'6dc57b4d6f92a0a18020af701c30c141d9ec553714067d2d6d96b9be6b1b5dce'}
for rel,pin in reviews.items():assert sha((h4/rel).read_bytes())==pin
prior=json.loads((h4/'acceptance/first361.json').read_bytes())['kill_table']
same=[]
for row in pack['mutations']:
    for accepted in prior:
        if (row['path'],data['prepared_ready_rows'][row['id']]['mutant_sha256'])==(accepted['path'],accepted['mutant_sha256']):
            assert not set(row['primary_nodes'])<=set(accepted['primary_nodes']),'Already closed same fault/named witness must be reused, not rerun'
            same.append({'new_original_id':row['id'],'accepted_id':accepted['id'],'new_named_witnesses':row['primary_nodes'],'extra_distinct_credit':0})
assert not json.loads((h4/'runs/R0-R8-169-CEF/results.json').read_bytes())['results']
assert not (h4/'runs/R0-R8-175-SCRATCH').exists()
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':205,'original_obligations':206,
 'root_source_review':'ONE first-execution complete R0-R8 original206 obligation pack, physically dedup205. Old169 exact payloads preserved;6 source-sensitive rows independently reviewed,24 same-obligation current mappings reviewed with23strict metadata proposals+R1M3c observation;remaining7semantic original rows are observations. Cached strict classifier unchanged, no automatic exception credit. Root read all24 scoped old/new remaps and actual named assertion contracts, verified H2 _snap/ROUND_FLOOR/MONEY_QUANTUM native symbols and retained repaired formulas. Only M3/M4b consume source text/graph while syntax still valid; genuine AR-P04/RSK1 causal output required. Eight semantic/union observations retain actual raw errors for per-row qualification. Original canonical_json duplicate executes one union of4 caller primaries,0extra credit. Old175 preserved PREPAREDONLY, never launched. Reuse33 priorGREEN after exact proof checks; no old169native mutation existed or completed proof repeated.',
 'reviews_sha256':reviews,'same_fault_new_original_witnesses':same,'H4_full_acceptance':False,'phase_acceptance':False}
out=bundle/'root-frozen-review.json'
assert not out.exists()
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'R0-R8-205-ALL-CEF','bundle_sha256':sha(raw),'originals':206,'trials':205,'same_as_prior_actual_payloads_with_new_named_witnesses':len(same)}),flush=True)
