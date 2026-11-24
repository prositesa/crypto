import hashlib,json,pathlib,subprocess
repo=pathlib.Path(r'C:/Users/NSDAA/CRYPTO');b=repo/'.cache/integration/p6-core-trade-native-01a20b61/union-d9-v1';head='f7e33d38ccfdae2ef12a49d930464aa85691e3a7';manifest=json.loads((b/'prep/CONTEXT.json').read_text(encoding='utf-8'));guard=repo/'.cache/integration/p6-activation-pipeline-01a20b61/adoption-v2/source-guard.json';assert hashlib.sha256(guard.read_bytes()).hexdigest()=='537eb9393f938f39170df96670c4fe0158be79d1e0d1d288702ae5c8f48f2589'
raw=subprocess.run(['git','-C',str(repo),'diff-tree','-r','--raw','--no-commit-id','--no-abbrev','4b825dc642cb6eb9a060e54bf8d69288fbee4904',head,'--','*.py','pyproject.toml','deps/locks/core.lock','requirements-dev.lock','deploy/router/Dockerfile'],check=True,capture_output=True).stdout
rows=[(l.decode().split('\t',1)[0].split()[-2],l.decode().split('\t',1)[1]) for l in raw.splitlines()];assert all(n.endswith('.py') or n in {'pyproject.toml','deps/locks/core.lock','requirements-dev.lock','deploy/router/Dockerfile'} for _,n in rows)
p=subprocess.Popen(['git','-C',str(repo),'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE);data,error=p.communicate(('\n'.join(oid for oid,_ in rows)+'\n').encode());assert p.returncode==0,error;index=0;pins={}
for oid,name in rows:
 end=data.index(b'\n',index);header=data[index:end].split();assert header[0].decode()==oid and header[1]==b'blob';size=int(header[2]);start=end+1;value=data[start:start+size];assert data[start+size:start+size+1]==b'\n';index=start+size+1;path=b/'context-f7'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(value);pins[name]={'git_blob':oid,'sha256':hashlib.sha256(value).hexdigest(),'bytes':size}
assert index==len(data)
for name in manifest['paths']:
 before=manifest['before'][name]
 if before.get('state')=='NEW_PATH':assert name not in pins
 else:assert pins[name]['sha256']==before['sha256'],(name,pins[name],before)
(b/'prep/CONTEXT-F7-PINS.json').write_text(json.dumps(pins,indent=2)+'\n',encoding='utf-8');(b/'prep/CONTEXT-F7.json').write_text(json.dumps({'head':head,'base':'38dc1c03c40dce3b2a6711bf06ab07b3023fd698','all7_union_preimages_byteequal_d9':True,'activation_source_guard_sha256':hashlib.sha256(guard.read_bytes()).hexdigest(),'context_files':len(pins),'state':'CACHE_ONLY_PROPOSED_COHERENT_SOURCE_UNION_NOT_ROOT_ADOPTED','runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8');print('Captured actual f7 source;7 preimages equal d9; source guard verified; Python/config/Dockerfile only')
