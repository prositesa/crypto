import ast,difflib,hashlib,json,pathlib
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2');record=json.loads((b/'prep/ACTUAL-BRANCH-BEFORE.json').read_text(encoding='utf-8'));patch=[];rows=[]
for row in record['paths']:
 name=row['path'];new=(b/'candidate'/name).read_bytes();old=(b/'before'/name).read_bytes() if row['before_sha256']!='NEW_PATH' else None;ast.parse(new);patch += ['diff --git a/'+name+' b/'+name+'\n']
 if old is None:patch+=['new file mode 100644\n']
 patch+=difflib.unified_diff((old or b'').decode().splitlines(keepends=True),new.decode().splitlines(keepends=True),fromfile='a/'+name if old is not None else '/dev/null',tofile='b/'+name,n=3)
 rows.append({**row,'after_sha256':hashlib.sha256(new).hexdigest(),'bytes':len(new)})
(b/'SOURCE8.patch').write_bytes(''.join(patch).encode());data={'head_before':record['head'],'source_paths':rows,'patch_sha256':hashlib.sha256((b/'SOURCE8.patch').read_bytes()).hexdigest(),'held_incidentcontroller_sha256':record['held_incidentcontroller_sha256'],'status':'SOURCE_PREPARED_UNQUALIFIED_PENDING_ACTIVATION43_AND_PRIVILEGED_REVIEW','prior7_immutable_manifest':'781a426bc9df697f0a4830ecb6054689f62a5527a3654f98487e78741f998dfa','vendor_bytes_accessed':False,'runtime':'UNRUN'};(b/'SOURCE8-PINS.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8');print('Prepared guarded Source8 patch, no tracked writes yet')
