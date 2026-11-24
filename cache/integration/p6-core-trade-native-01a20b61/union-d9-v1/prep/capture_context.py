import hashlib,json,pathlib,subprocess
repo=pathlib.Path(r'C:/Users/NSDAA/CRYPTO');out=repo/'.cache/integration/p6-core-trade-native-01a20b61/union-d9-v1';p7=repo/'.cache/p7-claude-provider/continuation-20261124/brain-role-native-control';head='d9e9a9a04cc279dba4cfe2236d7296b07044f8e4';package=json.loads((p7/'SOURCE_PACKAGE.json').read_text(encoding='utf-8'));files=sorted({r['path'] for r in package['paths']}|{'scripts/linux_core_trade_control.py'})
for r in package['paths']:assert hashlib.sha256((p7/'candidate'/r['path']).read_bytes()).hexdigest()==r['target_sha256']
assert hashlib.sha256((p7/package['patch']).read_bytes()).hexdigest()==package['patch_sha256']
raw=subprocess.run(['git','-C',str(repo),'diff-tree','-r','--raw','--no-commit-id','--no-abbrev','4b825dc642cb6eb9a060e54bf8d69288fbee4904',head,'--','*.py','pyproject.toml','deps/locks/core.lock','requirements-dev.lock'],check=True,capture_output=True).stdout
rows=[(line.decode('utf-8').split('\t',1)[0].split()[-2],line.decode('utf-8').split('\t',1)[1]) for line in raw.splitlines()];assert all(n.endswith('.py') or n in {'pyproject.toml','deps/locks/core.lock','requirements-dev.lock'} for _,n in rows)
proc=subprocess.Popen(['git','-C',str(repo),'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE);data,err=proc.communicate(('\n'.join(oid for oid,_ in rows)+'\n').encode());assert proc.returncode==0,err
index=0; pins={}
for oid,name in rows:
 end=data.index(b'\n',index);header=data[index:end].split();assert header[0].decode()==oid and header[1]==b'blob';size=int(header[2]);start=end+1;value=data[start:start+size];assert data[start+size:start+size+1]==b'\n';index=start+size+1
 path=out/'context'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(value);pins[name]={'git_blob':oid,'sha256':hashlib.sha256(value).hexdigest(),'bytes':size}
assert index==len(data)
for name in files:
 if name in pins:
  for folder in ['before','candidate']:
   p=out/folder/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((out/'context'/name).read_bytes())
assert pins['tests/unit/service/trade_core_native_controls.py']['sha256']=='9bdd0135d628176c6373a390d9d37d8e90e2cafb59ca1acc9a6b9696fcdd1933'
record={'status':'CACHE_CONTEXT_ONLY_NO_SOURCE_WRITES_OR_TESTS','head':head,'paths':files,'context_python_files':len(rows),'owned_path_count':len(files),'before':{n:pins.get(n,{'state':'NEW_PATH'}) for n in files},'source_package_sha256':hashlib.sha256((p7/'SOURCE_PACKAGE.json').read_bytes()).hexdigest(),'source_package_patch_sha256':package['patch_sha256'],'core_packet_manifest_sha256':'183d13bf1001e53202db3c76c5e2067248c38fdc8c218e954c689fd95d6082e5','context_selection':'tracked Python sources only +explicit config/lock; no bootstrap TOML inventory/content','runtime':'UNRUN'}
(out/'prep/CONTEXT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');(out/'prep/CONTEXT-PINS.json').write_text(json.dumps(pins,indent=2)+'\n',encoding='utf-8');print(json.dumps(record,indent=2))
