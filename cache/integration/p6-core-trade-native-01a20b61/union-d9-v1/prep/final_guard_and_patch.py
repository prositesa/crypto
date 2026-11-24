import ast,difflib,hashlib,json,pathlib,shutil
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-d9-v1');p7=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-role-native-control');core=b.parent;delivery=b/'delivery';delivery.mkdir(exist_ok=True);sha=lambda d:hashlib.sha256(d).hexdigest()
def nodes(path):
 text=path.read_text(encoding='utf-8');result={}
 for n in ast.parse(text).body:
  name=n.name if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) else n.target.id if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) else n.targets[0].id if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) else None
  if name:result[name]=ast.get_source_segment(text,n)
 return result
before=nodes(b/'context-f7/scripts/linux_gate.py');after=nodes(b/'candidate/scripts/linux_gate.py')
protected=[n for n in before if n.startswith('_ROOT_ROLE_') and n!='_ROOT_ROLE_CASES']+['_ROOT_NATIVE_NAMESPACE_SOURCE','RouterLock','_RootRoleScope','_root_role_inner_retire','_root_role_host_cleanup','root_role_clean_command','root_role_start_command','root_role_mkrun_command','check_target','target_command','target_answer_problems','_root_role_boot_id','router_cli_incident_retire_main','_LAPTOP_UNLABELLED','_PRECONDITION_CENSUS_SOURCE','_PRECONDITION_ENFORCED']
assert all(before[n]==after[n] for n in protected),[n for n in protected if before[n]!=after[n]]
rb=nodes(b/'context-f7/scripts/linux_si9_root_control.py');ra=nodes(b/'candidate/scripts/linux_si9_root_control.py');root_changed=[n for n in rb if rb[n]!=ra.get(n)];assert set(root_changed)=={'ROLE_PRECONDITIONS','_ReleaseTrees','_release_payload','_release_recipe'},root_changed
heldfiles=[]
for name in ['scripts/linux_cli_install_control.py','scripts/linux_cli_incident_retire.py']:
 data=(b/'context-f7'/name).read_bytes();assert data==(b/'static-shadow-f7'/name).read_bytes();assert not (b/'candidate'/name).exists();heldfiles.append({'path':name,'sha256':sha(data),'byte_held':True})
# Reconstruct the exact applied digest provenance without rerunning any guard/test.
hashrows=[]
for rel in ['scripts/linux_gate.py','scripts/linux_si9_root_control.py']:
 final=nodes(b/'candidate'/rel)
 for folder in [p7/'before',p7/'candidate',b/'context-f7',b/'stage-p7',core/'before',core/'proposal-v1']:
  path=folder/rel
  if not path.exists():continue
  for n,old in nodes(path).items():
   if n not in final or old==final[n]:continue
   oldsha,newsha=sha(old.encode()),sha(final[n].encode())
   for t in (b/'candidate/tests/unit/scaffold').glob('test_linux_gate*.py'):
    prior=p7/'candidate'/t.relative_to(b/'candidate');oldtext=prior.read_text(encoding='utf-8');newtext=t.read_text(encoding='utf-8')
    if oldsha in oldtext and oldsha not in newtext and newsha in newtext:
     row={'consumer':t.relative_to(b/'candidate').as_posix(),'node':n,'before_sha256':oldsha,'after_sha256':newsha}
     if row not in hashrows:hashrows.append(row)
assert {r['node'] for r in hashrows}=={'_RootRoleFence','_router_role_run','router_main','router_role_inner_main'},hashrows
paths=json.loads((b/'prep/CONTEXT.json').read_text(encoding='utf-8'))['paths'];files=[];patch=[]
for name in paths:
 p=b/'candidate'/name;new=p.read_bytes();oldp=b/'context-f7'/name;old=oldp.read_bytes() if oldp.exists() else None
 files.append({'path':name,'before_sha256':sha(old) if old is not None else 'NEW_PATH','after_sha256':sha(new),'after_bytes':len(new)})
 patch += ['diff --git a/'+name+' b/'+name+'\n']
 if old is None:patch+=['new file mode 100644\n']
 patch += difflib.unified_diff((old or b'').decode().splitlines(keepends=True),new.decode().splitlines(keepends=True),fromfile='a/'+name if old is not None else '/dev/null',tofile='b/'+name,n=3)
 data=(b/'context-f7'/name).read_bytes() if oldp.exists() else None
 if data is not None:
  t=b/'apply-proof'/name;t.parent.mkdir(parents=True,exist_ok=True);t.write_bytes(data)
patch_data=''.join(patch).encode();(delivery/'native-case-union-F7.full.patch').write_bytes(patch_data)
proof={'state':'CACHE_CONTEXTUAL_SOURCE_UNION_STATIC_ONLY','coherent_source_head':'f7e33d38ccfdae2ef12a49d930464aa85691e3a7','actual_source_base_before_activation':'d9e9a9a04cc279dba4cfe2236d7296b07044f8e4','all7_preimages_equal_d9_f7':True,'files':files,'protected_gate_nodes_all_byte_held':protected,'root_control_existing_nodes_changed_only_P7':root_changed,'retained_native55_and_incident_files':heldfiles,'historical80573_8bcc':'UNCHANGED; not reclassified or repinned','current_hash_consumers':hashrows,'activation_adapter_sha256':'a32ad111d5a702796549203ee6daa6fec20cfc9deb1011c945d0b340e6af4b2c','adapter_requires_actual_activation35_builder4':True,'case_registry':['sbox-installed-role','sbox-installed-metadata','sbox-installed-adv12','cli-installed','brain-cli-installed','core-trade'],'historical_release_case':'still undeclared and refused before S2/S3 effects','Core_fixture_sha256':'9bdd0135d628176c6373a390d9d37d8e90e2cafb59ca1acc9a6b9696fcdd1933','Core_cases':10,'Core_closure_modules':293,'Core_wheels':20,'runtime':'UNRUN','source_adopted':False,'Root_main_joined':False,'patch_sha256':sha(patch_data)}
(delivery/'SOURCE-GUARD-PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'files':files,'protected_nodes':len(protected),'hash_rows':len(hashrows),'patch_sha256':sha(patch_data)},indent=2))
