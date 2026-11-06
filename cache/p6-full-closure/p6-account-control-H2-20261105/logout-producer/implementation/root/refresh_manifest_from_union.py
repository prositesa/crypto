from pathlib import Path
import hashlib
import json
import re
import tomllib

HERE=Path(__file__).resolve().parent
B=HERE.parents[1]
mapping=B/'effective43-union-20261105/UNION_MAP.json'
union=json.loads(mapping.read_text(encoding='utf-8'))
base=Path(union['basis']['manifest_absolute'])
manifest=json.loads(base.read_text(encoding='utf-8'))
def sha(data):return hashlib.sha256(data).hexdigest()
path='src/trader_safebox/data/MANIFEST.toml'
original=(base.parent/'source'/path).read_bytes()
assert sha(original)==manifest['files'][path]
old=tomllib.loads(original.decode('utf-8'))
old_rows={x['path']:x for x in old['file']}
assert len(old_rows)==len(old['file'])==291
files=dict(manifest['files'])
for item in union['paths']:
    candidate=Path(item['source_absolute'])
    data=candidate.read_bytes()
    assert sha(data)==item['sha256'],item['path']
    files[item['path']]=sha(data)
def member(name):
    return name!=path and (name.startswith(('src/trader_safebox/','tests/safebox/','tests/invariants/')) or name=='deps/locks/safebox.lock')
assert {n for n in manifest['files'] if member(n)}==set(old_rows)
wanted={n:d for n,d in files.items() if member(n)}
changed={n:d for n,d in wanted.items() if n in old_rows and old_rows[n]['sha256']!=d}
added={n:d for n,d in wanted.items() if n not in old_rows}
assert all(old_rows[n]['kind']=='FILE' for n in changed)
assert len(added)==4 and len(wanted)==295
source=original.decode('utf-8')
for name,digest in changed.items():
    pattern=r'(?ms)^\[\[file\]\]\n(?P<body>.*?)(?=^\[\[|\Z)'
    matches=[m for m in re.finditer(pattern,source) if re.search(r'^path = '+re.escape(json.dumps(name))+r'$',m['body'],re.M)]
    assert len(matches)==1,name
    match=matches[0];body=match.group(0)
    old_digest=old_rows[name]['sha256']
    assert body.count('sha256 = "'+old_digest+'"')==1
    newer=body.replace('sha256 = "'+old_digest+'"','sha256 = "'+digest+'"',1)
    source=source[:match.start()]+newer+source[match.end():]
for name,digest in sorted(added.items()):
    source+='\n\n[[file]]\npath = '+json.dumps(name)+'\nkind = "FILE"\nsha256 = "'+digest+'"\n'
new=tomllib.loads(source)
new_rows={x['path']:x for x in new['file']}
assert len(new_rows)==len(new['file'])==295
assert {k:v for k,v in old.items() if k!='file'}=={k:v for k,v in new.items() if k!='file'}
for name,row in old_rows.items():
    expected=dict(row)
    if name in changed:expected['sha256']=changed[name]
    assert new_rows[name]==expected,name
assert {n:r['sha256'] for n,r in new_rows.items()}==wanted
target=HERE/'files'/path
assert not target.exists()
target.parent.mkdir(parents=True,exist_ok=True)
target.write_text(source,encoding='utf-8',newline='\n')
proof={'status':'CACHE_ONLY_FILE_HASH_MEMBERSHIP_REFRESH; no native/TW1/fullgate acceptance',
       'union_map_sha256':sha(mapping.read_bytes()),'base_manifest_sha256':sha(original),'new_manifest_sha256':sha(target.read_bytes()),
       'rows_before':291,'rows_after':295,'changed_FILE_rows':changed,'added_FILE_rows':added,
       'all_old_PIN_INVARIANT_and_dependency_and_other_metadata_exact':True,
       'virtual_member_inventory_exact':True,
       'remaining':'Independent refresh review + actual assembled nativeTW1/currentarchitecture/gates; WHOLEimagecontext remains provisional, no source adoption.',
       'source_basis':'Exact frozen actual43 union proposals; not approved release/source. No kind, bound data, dependency, lock or approval classification change.'}
(HERE/'MANIFEST_REFRESH_REVIEW.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
