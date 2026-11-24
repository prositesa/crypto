import hashlib,json,pathlib,subprocess
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2');v=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control');p7=v.parent/'brain-role-native-control';package=json.loads((v/'FINAL_PACKAGE.json').read_text(encoding='utf-8'));reports=[]
for row in package['paths']:
 name=row['path'];ours=b/'candidate'/name;theirs=v/'candidate'/name
 if row['new_file']:
  assert not ours.exists() or ours.read_bytes()==theirs.read_bytes();ours.parent.mkdir(parents=True,exist_ok=True);ours.write_bytes(theirs.read_bytes());reports.append({'path':name,'new':True});continue
 base=v/'before'/name
 if not base.exists():base=p7/'candidate'/name
 assert hashlib.sha256(base.read_bytes()).hexdigest()==row['base_sha256'],name
 ours.write_bytes((b.parent/'union-d9-v1/candidate'/name).read_bytes())
 r=subprocess.run(['git','merge-file','--stdout','-L','CURRENT-COHERENT7','-L','P7-BRAIN6-BASE','-L','APPROVED-VENDOR',str(ours),str(base),str(theirs)],capture_output=True);assert 0 <= r.returncode < 128,(name,r.returncode,r.stderr);ours.write_bytes(r.stdout);reports.append({'path':name,'merge_exit':r.returncode,'conflict_markers':r.stdout.count(b'<<<<<<< ')})
(b/'prep/CONTEXT-MERGE-FIRST.json').write_text(json.dumps(reports,indent=2)+'\n',encoding='utf-8');print(json.dumps(reports,indent=2))
