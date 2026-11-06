from pathlib import Path
import hashlib
import json
import re
import tomllib

HERE=Path(__file__).resolve().parent
HELPER=HERE.parent/'helper-nostart-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(HELPER/'SOURCE_READY.json')=='f186be6b0481a45e4bdfd730c46ddf4fefb5de25c826ffef348fc4c3c06429f1'
assert sha(HELPER/'INDEPENDENT_CRITICAL_REVIEW_UID.json')=='7096d94e04ed095bc487e3e9d962ad34310194d7cb078b5aa17a9b906cc8396b'
name='src/trader_safebox/data/MANIFEST.toml'
path=HERE/'files'/name
old=path.read_bytes()
assert sha(path)=='dc59752ee158fb5acb16e09d413b4b9d46f40a6d346d0bce661f66d94acae9ec'
backup=HERE/'manifest-before-helper-delta.toml';assert not backup.exists();backup.write_bytes(old)
source=old.decode('utf-8');parsed=tomllib.loads(source)
rows={r['path']:r for r in parsed['file']}
pins={
 'src/trader_safebox/attestd/helper_client.py':'dec352ce6ff9ec7bf444c8c93fe2719d2fab726b3c38936b45a365091a1f3ae8',
 'tests/safebox/attestd/test_helper_client.py':'dcd0dc70daa84cb3dd4141ab050e0fb76668b4b756ef324d3932e3eb897e2ecd',
}
for n,d in pins.items():
    assert sha(HELPER/'files'/n)==d and rows[n]['kind']=='FILE'
    blocks=[m for m in re.finditer(r'(?ms)^\[\[file\]\]\n(?P<body>.*?)(?=^\[\[|\Z)',source)
            if re.search(r'^path = '+re.escape(json.dumps(n))+r'$',m['body'],re.M)]
    assert len(blocks)==1
    m=blocks[0];body=m.group(0)
    old_digest=rows[n]['sha256'];assert body.count('sha256 = "'+old_digest+'"')==1
    newer=body.replace('sha256 = "'+old_digest+'"','sha256 = "'+d+'"',1)
    source=source[:m.start()]+newer+source[m.end():]
after=tomllib.loads(source);newrows={r['path']:r for r in after['file']}
assert len(newrows)==len(rows)==295 and set(newrows)==set(rows)
for n,r in rows.items():
    expected=dict(r)
    if n in pins:expected['sha256']=pins[n]
    assert newrows[n]==expected
assert {k:v for k,v in parsed.items() if k!='file'}=={k:v for k,v in after.items() if k!='file'}
assert path.read_bytes()==old
path.write_text(source,encoding='utf-8',newline='\n')
result={'status':'CACHE_HASH_ONLY_HELPER_DELTA; no native/TW1/phaseacceptance',
        'before_manifest_sha256':hashlib.sha256(old).hexdigest(),'after_manifest_sha256':sha(path),
        'changed_FILE_rows_only':pins,'rows':295,'membership_and_all_PIN_INVARIANT_dependencies_exact':True,
        'source_basis':'Prior exact43union/MANIFESTdc597 plus independentlyreviewed separate helperdelta2files. Prospective44pathunion, not unmodifiedUIDV3 or pureGit.',
        'remaining':'Final44map/WHOLEimagefixture/Rootfreeze; actual causal/native/currentarchitecture/fullgates/oneintegratedbatchreview/verifiedmerge/release/deploy/full5/6'}
(HERE/'MANIFEST_HELPER_DELTA_REVIEW.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
