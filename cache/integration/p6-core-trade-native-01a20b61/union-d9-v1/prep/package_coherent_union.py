import hashlib,json,pathlib,shutil,zipfile
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-d9-v1');d=b/'delivery';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();proof=json.loads((d/'SOURCE-GUARD-PROOF.json').read_text(encoding='utf-8'));proof['root_control_existing_nodes_changed']=proof.pop('root_control_existing_nodes_changed_only_P7');proof['root_control_change_scope']='ROLE_PRECONDITIONS adds P7+Core; three release machinery nodes change only by exact P7 source package';(d/'SOURCE-GUARD-PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
for row in proof['files']:
 assert (b/'apply-proof'/row['path']).read_bytes()==(b/'candidate'/row['path']).read_bytes()
(d/'CACHE-PATCH-ROUNDTRIP.json').write_text(json.dumps({'git_apply_check_exit':0,'git_apply_exit':0,'all7_files_exact_byte_readback':True,'scope':'owned CACHE apply-proof only; no tracked source writes','patch_sha256':sha(d/'native-case-union-F7.full.patch'),'runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8')
static=d/'static';static.mkdir(exist_ok=True)
for name in ['STATIC-FIRST-F7.json','MYPY-FIRST-F7.txt','MYPY-FINAL-F7.txt','ACTUAL-WHEELS-CLOSURE.json','CORE-ACTUAL-CLOSURE-F7.json','CONTEXT-F7.json','CONTEXT.json','FIRST-CONTEXT-REFUSAL.json','FIRST-CORE-CONTEXT-REFUSAL.txt','CORE-PUBLIC-METADATA-CHECK.json']:
 shutil.copyfile(b/'prep'/name,static/name)
readme='''CACHE_ONLY_CONTEXTUAL_UNION_PREPARED_STATIC_GREEN_RUNTIME_UNRUN

Seven fixed source paths combine the original Core-trade packet183d13 with the
released P7 brain-cli-installed SOURCE_PACKAGE a73a284d/patchd79c31, current bf5
incident disposition, SHORT_TRACEBACK and _root_role_boot_id. All seven preimages
are byte-identical on d9 and actual activation35 branch f7e33d38ccfdae2ef12a49d930464aa85691e3a7.
This is a proposed coherent CACHE source union, not a claim Root merged or adopted it.

The incoming exact two-hunk import adapter a32ad111 is retained separately and
included in this coherent candidate ONLY with actual f7 builders: build_image_context
cc62524451a28372d134b9e59165ef9fc5d534b24d59356138afa21ccecf4833 and build_sbox_bootstrap
9a540000757c914623cb0e55022f30c524186c27ff6efda1d69d5b6d05b06cc3. It admits only the
new exact four-name import list. Do not apply this full union to old builder2 alone;
no dual/arbitrary import permission is added.

Before source adoption: Root durable seven-path lease + committed claim/normal sync;
exact clean expected-head; all seven before hashes; actual35 source/helper/control
pins and closure. Then git apply --check and exact contextual patch, never wholefile
copy over a newer Gate. Use current canonical checked_commit --expected-head and
its preflight support. One integrated exact-source review, official affected Linux
B/required A and existing closed target-specific native cases follow Root release.
No SSH/ACK/retirement/provider/paid/production/native action happened in this prep.

Every original privileged Root bootstrap/mkrun/clean/FD/parent/lock/namespace/timer
program and bf5 disposition entry is held. Native55 module and incidentcontroller
are byte-held; historical80573/8bcc pins remain historical and unchanged. Four
actual source-segment hash consumers are refreshed in two scaffold files. The
historical release-native-observe-hold case remains undeclared and refused before
S2/S3 effects. Six reviewed closed cases now include brain-cli-installed and core-trade.

Core uses the unchanged ten actual scenarios at controlSHA9bdd0135d628176c6373a390d9d37d8e90e2cafb59ca1acc9a6b9696fcdd1933,
native=True, actual CoreServer.start/_serve and SO_PEERCRED. The fixed worker has
real UID/GID0 (already allowed), no supplementary groups/capabilities, NNP1,
PDEATHSIG SIGKILL, its own session, closed inherited FDs and report4. Existing
Root FD3 180-second kernel lifetime and two-second owned retirement stay unchanged.
Functional waits remain FUNCTIONAL_JOURNAL_WAIT_MS. The source/ABI import closure
has293 project modules and20 exact hash-pinned wheels, four genuine ARM ELF modules;
ZIP/ELF/METADATA inspection is DATA only, no native module or project test was run.

Core acceptance remains UNRUN. A future pass is actual Core/OS/feed/borrow-lifetime
component evidence over minimal immutable domain input DATA. It does not prove
production Core1001/Portal1002 split, real Hub borrower/refcounts/transports, actual
Portal TLS/HTTP/SSE/default UI, PAPER durable recovery, activation, release/deploy,
or whole-phase acceptance. Router load and native timing must be measured at the
actual official run. Unit scaffold bookkeeping cannot serve as native evidence.
'''
(d/'README.txt').write_text(readme,encoding='utf-8')
manifest={'status':'CACHE_ONLY_CONTEXTUAL_UNION_PREPARED_STATIC_GREEN_RUNTIME_UNRUN','source_adopted':False,'root_main_joined':False,'source_owner_lease':'PENDING_ROOT_DURABLE_SIGNAL','coherent_context_head':'f7e33d38ccfdae2ef12a49d930464aa85691e3a7','context_base':'d9e9a9a04cc279dba4cfe2236d7296b07044f8e4','docs_source_equivalent':'38dc1c03c40dce3b2a6711bf06ab07b3023fd698','all7_preimages_equal_d9_f7':True,'files':proof['files'],'patch':'native-case-union-F7.full.patch','patch_sha256':sha(d/'native-case-union-F7.full.patch'),'inputs':{'Core183d_manifest_sha256':'183d13bf1001e53202db3c76c5e2067248c38fdc8c218e954c689fd95d6082e5','P7_SOURCE_PACKAGE_sha256':'a73a284de1ff1fe7df15536ba0bd4fb31eafdb04d02540a54c1daef9bea4d56e','P7_patch_sha256':'d79c31a752ca7d1cd2f481a3720891277f5bdf7d9488b942d4166c98a396687e','activation_import_adapter_sha256':'a32ad111d5a702796549203ee6daa6fec20cfc9deb1011c945d0b340e6af4b2c','activation35_actual_source_guard_sha256':'537eb9393f938f39170df96670c4fe0158be79d1e0d1d288702ae5c8f48f2589','actual_controls_sha256':proof['Core_fixture_sha256']},'static':{'Ruff':'GREEN7','format':'GREEN7','strict_Mypy':'GREEN7 normal imports, no incremental, actual f7 shadow','Case_registry':proof['case_registry'],'protected_gate_nodes_byteheld':len(proof['protected_gate_nodes_all_byte_held']),'current_source_hash_consumers':4,'historical80573_8bcc':'UNCHANGED','actual_closure_modules':293,'wheels':20,'native_ELF_data_members':4,'metadata_dependency_missing':0,'Windows_product_tests':0},'native':{'Core_scenarios':10,'target':'test only /172.31.0.3','leg':'B only','args':'none','UID_GID':[0,0,0],'caps':'all0, groups=[], NNP1','peer':'actual default CoreServer allowset and SO_PEERCRED; no patch','lifetime':'existing native180s +2s owned retirement; own child session/PDEATHSIG/reportFD4','runtime':'UNRUN','whole_Hub_Portal_phase_accepted':False},'adoption_requires':['Root durable source lease, local claim/normal sync and exact clean head preflight','actual activation35 plus exact four-name adapter must remain coherent','guard all before hashes, preserve incident/disposition and current independent source changes','integrated independent review and official affected x86 B/A before native','actual closed native job on dedicated phase target, native timing/router load and owned cleanup'],'proofs':[]}
for p in sorted(d.rglob('*')):
 if p.is_file() and p.name!='MANIFEST.json':manifest['proofs'].append({'path':p.relative_to(d).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size})
(d/'MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
archive=b/'native-case-union-F7-CACHE.zip';entries={}
for p in sorted((b/'candidate').rglob('*.py')):entries['candidate/'+p.relative_to(b/'candidate').as_posix()]=p
for p in sorted(d.rglob('*')):
 if p.is_file():entries['delivery/'+p.relative_to(d).as_posix()]=p
entries['incoming/ACTIVATION-IMPORT-ADAPTER.original.patch']=b/'prep/ACTIVATION-IMPORT-ADAPTER.original.patch'
for p in sorted((b.parent/'wheels').glob('*.whl')):entries['wheels/'+p.name]=p
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
 for name,p in entries.items():z.write(p,name)
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None and set(z.namelist())==set(entries)
 for name,p in entries.items():assert z.read(name)==p.read_bytes()
receipt={'status':manifest['status'],'manifest':str(d/'MANIFEST.json'),'manifest_sha256':sha(d/'MANIFEST.json'),'patch_sha256':manifest['patch_sha256'],'archive':str(archive),'archive_sha256':sha(archive),'entries':len(entries),'archive_CRC_and_all_bytes_verified':True,'source_files':7,'Core_scenarios':10,'Source_closure':293,'wheels':20,'static':'Ruff/format/strictMypy7 GREEN; ZIP/ELF/METADATA DATA only','runtime':'UNRUN','tracked_writes':0}
(b/'CACHE-DELIVERY-RECEIPT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8');print(json.dumps(receipt,indent=2))
