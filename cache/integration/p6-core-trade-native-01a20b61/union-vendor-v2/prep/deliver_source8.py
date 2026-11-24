import ast,hashlib,json,pathlib,subprocess,zipfile,datetime
root=pathlib.Path('C:/Users/NSDAA/CRYPTO');b=root/'.cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2';repo=root/'.claude/worktrees/p6-native-case-union-01a20b61';seven=b.parent/'union-d9-v1';vendor=root/'.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control';out=b/'delivery';out.mkdir(exist_ok=True)
sha=lambda data:hashlib.sha256(data).hexdigest()
def write(name,obj):
 (out/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def git(*a):return subprocess.run(['git','-C',str(repo),*a],check=True,capture_output=True).stdout
def nodes(data):
 s=data.decode();d={}
 for n in ast.parse(s).body:
  key=n.name if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) else n.target.id if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) else n.targets[0].id if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) else None
  if key:d[key]=ast.get_source_segment(s,n)
 return d
pins=json.loads((b/'SOURCE8-PINS.json').read_text());paths=[r['path'] for r in pins['source_paths']];head=git('rev-parse','HEAD').decode().strip();assert head=='dde7b12f63bcd83596d5a313bbd1c0f40c79659b';assert not git('status','--porcelain','--untracked-files=no','--',*paths,'docs/HANDOFF.md','docs/spec/mistakes-ledger.md');assert git('rev-parse','refs/remotes/origin/codex/p6-native-case-union-01a20b61').decode().strip()==head
for row in pins['source_paths']:
 data=git('show',head+':'+row['path']);assert sha(data)==row['after_sha256'];assert data==(b/'candidate'/row['path']).read_bytes();p=out/'source'/row['path'];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
patch=git('diff','--binary','--full-index',pins['head_before'],head,'--',*paths);(out/'SOURCE8.full-index.patch').write_bytes(patch)
base='17602f4fb46584996fac36f7438878afb70c86d4';all_changed=git('diff','--name-only',base,head,'--').decode().splitlines();assert set(all_changed)==set(paths)|{'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'};src_before=git('rev-parse',base+':src').decode().strip();src_after=git('rev-parse',head+':src').decode().strip();assert src_before==src_after
old=nodes((b/'before/scripts/linux_gate.py').read_bytes());new=nodes(git('show',head+':scripts/linux_gate.py'));vn=nodes((vendor/'candidate/scripts/linux_gate.py').read_bytes());guard7=json.loads((seven/'delivery/SOURCE-GUARD-PROOF.json').read_text());held=[]
for key in guard7['protected_gate_nodes_all_byte_held']:
 if key=='_ROOT_ROLE_START':continue
 assert old[key]==new[key],key;held.append({'node':key,'sha256':sha(new[key].encode())})
assert new['_ROOT_ROLE_START']==vn['_ROOT_ROLE_START'];assert 'initial=180000000000, interval=0' in new['_ROOT_ROLE_START']
r_old=nodes((b/'before/scripts/linux_si9_root_control.py').read_bytes());r_new=nodes(git('show',head+':scripts/linux_si9_root_control.py'));limits=[]
for key in ('ROLE_MANIFEST_LIMIT','ROLE_ARTIFACT_LIMIT','ROLE_FILE_COUNT_LIMIT','ROLE_FILE_MODE'):
 assert r_old[key]==r_new[key];limits.append({'node':key,'sha256':sha(r_new[key].encode())})
held_files=[]
for name in ('scripts/linux_cli_install_control.py','scripts/linux_cli_incident_retire.py'):
 prior=git('show',base+':'+name);current=git('show',head+':'+name);assert prior==current;held_files.append({'path':name,'sha256':sha(current),'byte_held_to_base':True})
control=git('show',head+':tests/unit/service/trade_core_native_controls.py');assert sha(control)=='9bdd0135d628176c6373a390d9d37d8e90e2cafb59ca1acc9a6b9696fcdd1933';ct=ast.parse(control);assignment=next(n for n in ct.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='SCENARIOS');scenarios=[n.id for n in assignment.value.elts];assert len(scenarios)==10
# Evaluate only literal case registry names from static AST, never import the gate.
nt=ast.parse(git('show',head+':scripts/linux_gate.py'));case_node=next(n for n in nt.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_ROOT_ROLE_CASES');resolved={'BRAIN_CLI_NATIVE_CASE':'brain-cli-installed','BRAIN_CLI_APPROVED_NATIVE_CASE':'brain-cli-approved-installed'};cases=[n.value if isinstance(n,ast.Constant) else resolved[n.id] for n in case_node.value.args[0].elts];assert len(cases)==7
static=[];ruff=str(root/'.venv/Scripts/ruff.exe')
for command in ([ruff,'check','--no-cache',*paths],[ruff,'format','--no-cache','--check',*paths]):
 result=subprocess.run(command,cwd=repo,capture_output=True,text=True);static.append({'argv':command,'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr});assert result.returncode==0
mypy=(b/'prep/MYPY8-ACTUAL-WT.txt').read_text();assert mypy.strip()=='Success: no issues found in 8 source files'
write('STATIC8.json',{'head':head,'Ruff_format':static,'strict_Mypy':{'status':'GREEN8','proof':'MYPY8-ACTUAL-WT.txt','source_pins_match_committed':True},'Windows_product_tests':0,'runtime':'UNRUN'})
(out/'MYPY8-ACTUAL-WT.txt').write_bytes((b/'prep/MYPY8-ACTUAL-WT.txt').read_bytes())
write('SOURCE-GUARD-PROOF.json',{'head':head,'base':base,'claim':pins['head_before'],'lease':'ca2e408c818610af95f49dc588c4399b3992f4e5','tracked_source_paths':pins['source_paths'],'all_changed_paths':all_changed,'src_tree_before':src_before,'src_tree_after':src_after,'protected_gate_nodes_byteheld':held,'root_start_exception':{'node':'_ROOT_ROLE_START','exact_approved_vendor_candidate':True,'sha256':sha(new['_ROOT_ROLE_START'].encode()),'Root180s_timer_literal_held':True,'scope':'fixed approved gzip intake only; generic32MiB otherwise unchanged'},'generic_root_limits_byteheld':limits,'held_files':held_files,'historical80573_8bcc':'UNCHANGED_HISTORICAL_NOT_REPINNED','current_hash_consumers_proof':'HASH-CONSUMERS.json','root_latest_incidentcontroller':'Parent owns later9d66 transport fix outside8; ordinary join must preserve it. This branch holds its base eab.','runtime':'UNRUN','vendor_bytes_accessed':False})
for name in ('HASH-CONSUMERS.json','GENERIC-LIMITS-PROOF.json','INPUTS.json'):(out/name).write_bytes((b/'prep'/name).read_bytes())
for name in ('CORE-ACTUAL-CLOSURE-F7.json','ACTUAL-WHEELS-CLOSURE.json','CORE-PUBLIC-METADATA-CHECK.json'):
 p=seven/'prep'/name;assert p.is_file();(out/name).write_bytes(p.read_bytes())
write('NATIVE-CONTRACT.json',{'source_head':head,'Core_fixture_sha256':sha(control),'Core_scenario_count':10,'Core_scenarios':scenarios,'case_registry_count':7,'case_registry':cases,'Core_target':'test /172.31.0.3 only','P7_target':'test2 /172.31.0.4 only','Core_leg':'B only','Core_arbitrary_args':False,'Core_native_argument':True,'Core_peer':'actual CoreServer.start/_serve and SO_PEERCRED; existing allowed kernelUID0, no authority patch','Core_UID_GID':[0,0,0],'Core_groups':[],'Core_caps':'all five capsets0; NNP1','Core_lifetime':'own session, PDEATHSIGSIGKILL, original native180s timerFD3, reportFD4, parent PID/starttime,2s bounded retirement','native55_cli_only':'byte-held','vendor_case':'exact fixed approved gzip/intake/ELF exception only; rawELF not executed','closure_status':'F7 provisional293modules/20wheels/4ARM64ELF static-data proof; must refresh final43 actual closure before qualification','runtime':'UNRUN','native_jobs':0,'SSH':0,'Hub_accepted':False,'Portal_accepted':False,'whole_phase_accepted':False,'production_release_accepted':False})
prior7=[('delivery/MANIFEST.json','781a426bc9df697f0a4830ecb6054689f62a5527a3654f98487e78741f998dfa'),('delivery/native-case-union-F7.full.patch','b691fab790f7e9bb7763094c0c7c12d3be3190b05857fbba4f752b3b8ccfe14c'),('native-case-union-F7-CACHE.zip','d8b694fcb12772957b8d8ad1b141cbf6e3a40e0f48e2d8c708a9deb311841995')]
for name,digest in prior7:assert sha((seven/name).read_bytes())==digest
manifest={'status':'SOURCE8_CLEAN_PUSHED_STATIC_GREEN_UNQUALIFIED_PENDING_ACTIVATION43_PRIVILEGED_REVIEW_GATES','source_head':head,'branch':'codex/p6-native-case-union-01a20b61','base':base,'root_main_joined':False,'activation43_final_bound':False,'source_paths':pins['source_paths'],'patch':'SOURCE8.full-index.patch','patch_sha256':sha(patch),'prior7_immutable':dict(prior7),'vendor_manifest_sha256':sha((vendor/'FINAL_PACKAGE.json').read_bytes()),'vendor_patch_sha256':sha((vendor/'BRAIN_APPROVED_VENDOR.full-index.patch').read_bytes()),'activation_adapter_sha256':'a32ad111d5a702796549203ee6daa6fec20cfc9deb1011c945d0b340e6af4b2c','static':{'Ruff':'GREEN8','format':'GREEN8','strict_Mypy':'GREEN8','source_guard':'GREEN20held+exactRootSTARTvendor_exception','cases':7,'Core_scenarios':10,'closure':'F7 provisional293modules/20wheels; final43 requires rebind'},'provenance':'Source7 immutable + exact vendor6 contextual extension; source35/43 not edited','remaining':['Parent ordinary joins final activation43 and current incidentcontroller preserving disjoint observer fix','Refresh only actual final43 closure/wheel/IMAGE/Kernel/current case consumers; historical80573/8bcc stay held','One integrated privileged independent exact-source review','Official full pre-gate and selected x86 B/required A at coherent clean source','Official native dedicated-target realUID/caps/NNP/lifetime/timing/router-load/cleanup acceptance','Separate real wholeHub/Portal/default/E2E/PAPER/durable/recovery and phase obligations'],'runtime':'UNRUN','vendor_bytes_read_or_executed':False,'files':[]}
for p in sorted(out.rglob('*')):
 if p.is_file():manifest['files'].append({'path':p.relative_to(out).as_posix(),'sha256':sha(p.read_bytes()),'bytes':p.stat().st_size})
write('MANIFEST.json',manifest)
archive=b/'SOURCE8-CACHE-REVIEWABLE.zip';assert not archive.exists()
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
 for p in sorted(out.rglob('*')):
  if p.is_file():z.write(p,p.relative_to(out).as_posix())
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None
 for i in z.infolist():assert z.read(i)==(out/i.filename).read_bytes()
receipt={'source_head':head,'manifest_sha256':sha((out/'MANIFEST.json').read_bytes()),'archive':str(archive),'archive_sha256':sha(archive.read_bytes()),'patch_sha256':sha(patch),'entries':len(list(out.rglob('*'))),'byte_CRC_verified':True,'status':manifest['status'],'sync':'claim attempt57538 LOCK_HELD preserved; final sync86336 in progress','runtime':'UNRUN'}
(b/'DELIVERY-RECEIPT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8');print(json.dumps(receipt,indent=2))
