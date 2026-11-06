from pathlib import Path
import hashlib
import json
import tomllib

HERE=Path(__file__).resolve().parent
HELPER=HERE.parent/'helper-nostart-v2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(HELPER/'SOURCE_READY.json')=='73b6f23de5c3c12712faf3ba37eec0a64a0445bbf48b12a2329d5a1948594db8'
assert sha(HELPER/'INDEPENDENT_DELTA_REVIEW_UID.json')=='380e22f4551b53e6a1b631c19147aa6065bade9327bb824065402db26b54220c'
path=HERE/'files/src/trader_safebox/data/MANIFEST.toml'
old=path.read_bytes();assert sha(path)=='414d814d6a98ddda00c2b13b49d4b85df4328d6ea49641cb5491302bffe98ad1'
backup=HERE/'manifest-helper-v1-414d.toml';assert not backup.exists();backup.write_bytes(old)
pairs={
 'src/trader_safebox/attestd/helper_client.py':('dec352ce6ff9ec7bf444c8c93fe2719d2fab726b3c38936b45a365091a1f3ae8','5cd4ca5c7a9ed577341cfbb48daea824f927ed675ffdec71506b764dea3f68dc'),
 'tests/safebox/attestd/test_helper_client.py':('dcd0dc70daa84cb3dd4141ab050e0fb76668b4b756ef324d3932e3eb897e2ecd','d3ad9426545c6fa2a37fe870a096ce8d8e189f9d3308c8723b6acfcb38a3ea33'),
}
source=old.decode('utf-8');parsed=tomllib.loads(source);rows={r['path']:r for r in parsed['file']}
for name,(previous,current) in pairs.items():
    assert sha(HELPER/'files'/name)==current and rows[name]['kind']=='FILE' and rows[name]['sha256']==previous
    assert source.count('sha256 = "'+previous+'"')==1
    source=source.replace('sha256 = "'+previous+'"','sha256 = "'+current+'"',1)
after=tomllib.loads(source);newrows={r['path']:r for r in after['file']}
assert len(newrows)==len(rows)==295
for name,row in rows.items():
    expected=dict(row)
    if name in pairs:expected['sha256']=pairs[name][1]
    assert newrows[name]==expected
assert {k:v for k,v in parsed.items() if k!='file'}=={k:v for k,v in after.items() if k!='file'}
assert path.read_bytes()==old
path.write_text(source,encoding='utf-8',newline='\n')
result={'status':'CACHE_HASH_ONLY_HELPER_V2_DELTA_NOT_NATIVE_OR_ACCEPTED','before_sha256':hashlib.sha256(old).hexdigest(),
        'after_sha256':sha(path),'changed_FILE_rows':{n:v[1] for n,v in pairs.items()},'all_other_rows_kinds_PIN_INVARIANT_dependencies_exact':True,
        'rows':295,'helper_V1_SCOPE':'STATUS-only bounded source, originals preserved; V2 adds exact CALL/LOGIN local mismatch typed-source path only, backenddebt/wholefindingintegrationOPEN',
        'remaining':'IntegrationWIP/finalimagefixture/nativecurrentarchitecture/fullgates/integratedbatchreview/verifiedmerge/release/deploy/full5/6'}
(HERE/'MANIFEST_HELPER_V2_DELTA.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
