import ast,hashlib,importlib.util,json,pathlib,zipfile,email
from packaging.requirements import Requirement
from packaging.markers import default_environment
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-d9-v1');script=b/'candidate/scripts/linux_core_trade_control.py';t=ast.parse(script.read_bytes());pins=next(ast.literal_eval(n.value) for n in t.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='WHEELS');assert len(pins)==20
core_lock=(b/'context-f7/deps/locks/core.lock').read_text(encoding='utf-8');dev=(b/'context-f7/requirements-dev.lock').read_text(encoding='utf-8');rows=[];metadata={};requirements=[];elf=[]
spec=importlib.util.spec_from_file_location('_core_zip_data_validator',script);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
merged={}
for name,pin in pins.items():
 path=b.parent/'wheels'/name;data=path.read_bytes();assert hashlib.sha256(data).hexdigest()==pin;assert pin in core_lock or pin in dev,(name,'not in actual joined locks')
 members=module.wheel_files(name,data);assert not merged.keys()&members.keys();merged.update(members)
 with zipfile.ZipFile(path) as z:
  n=next(n for n in z.namelist() if n.endswith('.dist-info/METADATA'));m=email.message_from_bytes(z.read(n));key=m['Name'].lower().replace('_','-');metadata[key]=m['Version'];requirements += [(key,v) for v in m.get_all('Requires-Dist',[])]
 rows.append({'name':name,'sha256':pin,'bytes':len(data),'members':len(members)})
 elf += [{'wheel':name,'member':n,'sha256':hashlib.sha256(v).hexdigest()} for n,v in members.items() if n.endswith('.so')]
env=default_environment();env.update({'os_name':'posix','sys_platform':'linux','platform_machine':'aarch64','platform_system':'Linux','python_version':'3.14','python_full_version':'3.14.8','implementation_name':'cpython','extra':''});missing=[]
for parent,text in requirements:
 req=Requirement(text)
 if req.marker and not req.marker.evaluate(env):continue
 key=req.name.lower().replace('_','-');version=metadata.get(key)
 if version is None or not req.specifier.contains(version):missing.append({'from':parent,'requires':str(req),'present':version})
assert not missing,missing;assert sum(map(len,merged.values()))<=module.MAX_EXPANDED
closure=json.loads((b/'prep/CORE-ACTUAL-CLOSURE-F7.json').read_text(encoding='utf-8'));roots={n.split('.')[0] for n in closure['third_party_importers']};assert roots=={'pytest','pydantic','pydantic_core','cryptography','websockets','httpx2'}
record={'kind':'STATIC_DATA_ONLY_NO_PROJECT_OR_NATIVE_EXTENSION_IMPORT','head':'f7e33d38ccfdae2ef12a49d930464aa85691e3a7','controls_sha256':closure['controls_sha256'],'module_closure_count':len(closure['modules']),'wheel_count':len(rows),'wheels':rows,'metadata_versions':metadata,'metadata_missing':missing,'ELF_AARCH64_members':elf,'merged_members':len(merged),'merged_expanded_bytes':sum(map(len,merged.values())),'core_lock_sha256':hashlib.sha256((b/'context-f7/deps/locks/core.lock').read_bytes()).hexdigest(),'dev_lock_sha256':hashlib.sha256((b/'context-f7/requirements-dev.lock').read_bytes()).hexdigest(),'runtime':'UNRUN'}
(b/'prep/ACTUAL-WHEELS-CLOSURE.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'modules':len(closure['modules']),'wheels':len(rows),'native_ELF':len(elf),'metadata_missing':missing,'expanded_bytes':record['merged_expanded_bytes'],'runtime':'UNRUN'},indent=2))
