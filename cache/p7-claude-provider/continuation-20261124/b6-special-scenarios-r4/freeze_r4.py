"""Freeze source-only R4 packet with byte apply proofs; never run product/delete."""
import ast, hashlib, json, os, subprocess, zipfile
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=ROOT/'.cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4';PARENT=HERE.parent
P6='f6f239c02184088cefeafcc9753ea1f789212484';R1='e191dd12a31089c465ce56c54016e378a58c9b56'
BASE=PARENT/'b6-composed-acceptance';R3=PARENT/'b6-call-scenarios-r3';R23=PARENT/'b6-security-calls-union-r23'
pins={BASE:'d833af9424d2fcff733771436a54714d7bbe8019546030241daa7491006793e6',R3:'0e1388397941076167835db68be3ecd2c223e5dba584616001b7e55a17dc8d4d',PARENT/'b6-security-controls-r2':'91b8ee00a2f94322c3859857454573266b0257ffdb3aacc14c4cd5401def5ddb',R23:'390605050a68ad01575b187e86f0795f6120eee34e30b562f8393c22ffe1ed01',HERE/'status-admission':'f0f49de74381984d2d72496360467caed6913b59e862e902c7b9e4e2e6dc581b'}
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode('ascii')+b'\0'+b).hexdigest()
def dump(name,d):
 p=HERE/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8',newline='\n')
def git(cwd,*args):
 assert cwd==ROOT or cwd.resolve().is_relative_to(HERE.resolve())
 p=subprocess.run(['git',*args],cwd=cwd,env=env,capture_output=True,check=False);assert p.returncode==0,(args,p.stderr.decode('utf-8'));return p.stdout
def named(data):
 result={}
 for n in ast.parse(data).body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):k=n.name
  elif isinstance(n,ast.Assign):k=','.join(ast.unparse(t) for t in n.targets)
  elif isinstance(n,ast.AnnAssign):k=ast.unparse(n.target)
  else:k=type(n).__name__+':'+ast.unparse(n).splitlines()[0]
  original=k;i=1
  while k in result:i+=1;k=original+'#'+str(i)
  result[k]=n
 return result
for p,pin in pins.items():assert sha((p/'MANIFEST.json').read_bytes())==pin,str(p)
static=json.loads((HERE/'STATIC.json').read_text(encoding='utf-8'));assert static['verdict']=='GREEN'
source={p.relative_to(HERE/'source').as_posix():p.read_bytes() for p in (HERE/'source').rglob('*') if p.is_file()}
new={'tests/unit/deploy/brain_special_process.py','tests/unit/deploy/brain_special_status.py','tests/unit/deploy/test_brain_exec_failure_marker.py','tests/unit/brain/test_account_status_nonzero.py'}
rows=[];before={};inverse=[]
for name,data in sorted(source.items()):
 if name.endswith('.py'):assert static['source'][name]['sha256']==sha(data)
 else:json.loads(data)
 old=None;origin=None
 if name not in new:
  for packet in (R3,BASE):
   p=packet/'source'/name
   if p.exists():old=p.read_bytes();origin=str(packet/'MANIFEST.json');break
  if old is None:old=git(ROOT,'show',P6+':'+name);origin=P6
  p=HERE/'before'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(old);before[name]=old
  if name.endswith('.py'):
   a,b=named(old),named(data);changed=[k for k in a if k not in b or ast.dump(a[k])!=ast.dump(b[k])];added=[k for k in b if k not in a]
   classes=[]
   for k in changed:
    if isinstance(a[k],ast.ClassDef) and k in b and isinstance(b[k],ast.ClassDef):
     am={n.name:n for n in a[k].body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};bm={n.name:n for n in b[k].body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
     classes.append({'class':k,'changed_methods':[n for n in am if n not in bm or ast.dump(am[n])!=ast.dump(bm[n])],'all_other_methods_AST_held':True})
   inverse.append({'path':name,'changed_top_level':changed,'added_top_level':added,'class_methods':classes,'all_other_top_level_AST_held':True})
 rows.append({'path':name,'new_file':name in new,'before_context':origin,'before_sha256':None if old is None else sha(old),'after_sha256':sha(data),'before_blob':'0'*40 if old is None else blob(old),'after_blob':blob(data),'bytes':len(data)})
# Product source is current f6f/e191, not old whole-file snapshots.
product=[]
for row in rows:
 if row['path'].startswith(('src/','deploy/')):
  name=row['path'];old=before[name];current=git(ROOT,'show',R1+':'+name);assert old==current
  product.append({'path':name,'f6f_and_actual_e191_before_byte_match':True,'before_sha256':sha(old),'after_sha256':row['after_sha256']})
dump('AST_PROOF.json',{'format':'p7.b6.special-eight.inverse-ast.v1','changes':inverse,'no_tracked_writes':True,'runtime':'UNRUN','all_other_AST_held':True})
root_name='scripts/linux_si9_root_control.py';gate_name='scripts/linux_gate.py';fixture='tests/unit/deploy/test_brain_spawn_helper.py'
rn=named(source[root_name]);gn=named(source[gate_name]);base_gn=named(before[gate_name]);base_rn=named(before[root_name])
assert ast.dump(gn['_root_role_case'])==ast.dump(base_gn['_root_role_case'])
assert ast.dump(rn['_release_entry'])==ast.dump(base_rn['_release_entry'])
const=rn['B6_SCENARIOS'];assert isinstance(const,ast.Assign);scenarios=ast.literal_eval(const.value);assert scenarios==tuple(f'S{i:02d}' for i in range(1,27))
pin_node=rn['B6_FIXTURE_SHA256'];assert ast.literal_eval(pin_node.value)==sha(source[fixture])
required=ast.literal_eval(gn['_BRAIN_COMPOSED_REQUIRED_SOURCE'].value.args[0])
export=rn['_b6_export'];tests_node=next(n for n in ast.walk(export) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='tests' for t in n.targets))
exported={fixture if isinstance(n,ast.Name) and n.id=='B6_FIXTURE' else ast.literal_eval(n) for n in tests_node.value.elts}
corpus=[]
for scenario in scenarios:
 p=next((ROOT/'tests/fixtures/brain/claude_cli').glob(scenario.lower()+'-*.json'));raw=p.read_bytes();name=p.relative_to(ROOT).as_posix();assert git(ROOT,'show',P6+':'+name)==raw
 assert name in required and name in exported
 d=json.loads(raw);corpus.append({'scenario':scenario,'path':name,'sha256':sha(raw),'kind':d['input']['kind'],'signal':d['input']['signal'],'stop':d['input']['stop'],'expected_reason':d['expect']['reason']})
dump('CORPUS_PIN.json',{'actual_corpus_f6f_matches_read_bytes':True,'rows':corpus,'expected_oracle':'original independent MATRIX/corpus only; no evaluate readback','runtime':'UNRUN'})
consumers=[]
for name,wanted in {
 root_name:('_release_drop','_release_native_child','_b6_worker_drop','_b6_export','run_brain_composed_fixture'),
 fixture:('native_composed_case','prepare_case','attestd_worker','runner_worker','helper_connection','_B6AttestServer','CorpusStatusPolicy','_b6_status_connection','_b6_worker','_b6_start_worker'),
 'deploy/router/brain_spawn_helper.py':('_bridge_main','_ready','_refusal_code','_send_error','_finish_stage'),
 'tests/unit/deploy/brain_special_process.py':('cancel_invocation','core_cancel_peer','cancel_runner_session','memory_preflight','assert_process_result'),
 'tests/unit/deploy/brain_special_status.py':('status_backend','status_runner','run_model_refusal','status_helper_budget','status_remaining_budget'),
}.items():
 data=source[name];ns=named(data)
 for method in wanted:
  n=ns[method];consumers.append({'path':name,'name':method,'line':n.lineno,'end_line':n.end_lineno,'file_sha256':sha(data),'AST_sha256':sha(ast.dump(n).encode('utf-8'))})
dump('CONSUMER_PIN.json',{'format':'p7.b6.special-eight.original-consumers.v1','rows':consumers,'product_source_before_current_e191':product,'original_finite_Root_route_AST_held':True,'original_Root_180s_entry_AST_held':True,'typed_status_admission_child_manifest':pins[HERE/'status-admission'],'source_adopted':False,'runtime':'UNRUN','all_26_SOURCE_wired_proposal_only':True,'Core_peer_stamp':'actual original BrainLinkClient read, bound to actual1001 worker; no self-probe/ACKflag','S20_headroom':'native cgroup/current/MemAvailable code wired; no measurement/allocation executed'})
dump('R23_CONTEXT.json',{'absolute_manifest':str(R23/'MANIFEST.json'),'manifest_sha256':pins[R23],'fixture_sha256':sha((R23/'source'/fixture).read_bytes()),'actual_base':R1,'R23_modified':False,'R4_applies_to_R23_without_contextual_join':False,'instructions':'INTEGRATION.md'})
# Every import from the new modules is exported or lies in the original three full src roots.
tracked=set(git(ROOT,'ls-tree','-r','--name-only',P6).decode('utf-8').splitlines())|set(source)
selected={n for n in tracked if n in exported or n.startswith(('src/trader_domain/','src/trader_harness/','src/trader_safebox/'))}
missing=[];project_imports=[]
for name in (fixture,'tests/unit/deploy/brain_special_process.py','tests/unit/deploy/brain_special_status.py'):
 for n in ast.walk(ast.parse(source[name])):
  if isinstance(n,ast.ImportFrom) and n.module:
   stems=[n.module.replace('.','/')]
   stems += [(n.module+'.'+a.name).replace('.','/') for a in n.names]
   for stem in stems:
    for prefix in ('','src/'):
     for suffix in ('.py','/__init__.py'):
      target=prefix+stem+suffix
      if target in tracked:
       project_imports.append(target)
       if target not in selected:missing.append(target)
assert not missing,missing
dump('NATIVE_EXPORT_CLOSURE.json',{'static_only':True,'root_exported_files':len(selected),'new_entry_project_imports':sorted(set(project_imports)),'missing_project_imports':[],'corpus26_and_modules_exported':True,'original_three_src_roots_exported':True,'no_Core_runtime_or_second_Root_controller_imported':True,'runtime':'UNRUN'})
# Owned git repositories are retained. No recursive delete or reverse apply occurs.
build=HERE/'patch-build';proof=HERE/'apply-proof';assert not build.exists() and not proof.exists()
for directory in (build,proof):
 directory.mkdir();git(directory,'init','--quiet');git(directory,'config','core.autocrlf','false')
 for name,data in before.items():
  p=directory/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
git(build,'add','--',*before)
tree=git(build,'write-tree').decode('ascii').strip()
for name,data in source.items():
 p=build/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
git(build,'add','-N','--',*sorted(new))
patch=git(build,'diff','--full-index','--binary','--no-ext-diff','--');patch_name='B6_SPECIAL_SCENARIOS.full-index.patch';(HERE/patch_name).write_bytes(patch)
git(proof,'apply','--check',str(HERE/patch_name));git(proof,'apply',str(HERE/patch_name));matches=[]
for name,data in source.items():
 assert (proof/name).read_bytes()==data;matches.append({'path':name,'sha256':sha(data),'byte_match':True})
git(proof,'apply','--reverse','--check',str(HERE/patch_name))
dump('PATCH_PROOF.json',{'full_index':True,'base_composite_tree':tree,'patch_sha256':sha(patch),'apply_check':'GREEN','apply_bytes':matches,'inverse_check_only_no_reverse_apply':'GREEN','deletion_attempted':False,'owned_build_and_apply_proof_retained':True})
docs=['ADOPTION.md','INTEGRATION.md','LESSON.md','CAUSAL_AND_MUTANTS.md']
artifacts=['STATIC.json','AST_PROOF.json','CONSUMER_PIN.json','CORPUS_PIN.json','R23_CONTEXT.json','NATIVE_EXPORT_CLOSURE.json','PATCH_PROOF.json',patch_name,*docs]
artifacts += ['source/'+name for name in sorted(source)]+['before/'+name for name in sorted(before)]
dump('ARCHIVE_CONTENTS.json',{name:{'sha256':sha((HERE/name).read_bytes()),'bytes':(HERE/name).stat().st_size} for name in artifacts});artifacts.append('ARCHIVE_CONTENTS.json')
archive_name='B6_SPECIAL_SCENARIOS_PACKET.zip'
with zipfile.ZipFile(HERE/archive_name,'w',zipfile.ZIP_DEFLATED) as z:
 for name in artifacts:z.writestr(name,(HERE/name).read_bytes())
with zipfile.ZipFile(HERE/archive_name) as z:
 assert z.testzip() is None;assert set(z.namelist())==set(artifacts);assert all(z.read(name)==(HERE/name).read_bytes() for name in artifacts)
dump('ARCHIVE_PROOF.json',{'archive':archive_name,'sha256':sha((HERE/archive_name).read_bytes()),'members':len(artifacts),'CRC_and_all_member_bytes_match':True});artifacts += [archive_name,'ARCHIVE_PROOF.json']
manifest={'format':'p7.b6.special-eight.complete-cache-code-proposal.v1','base_product':P6,'base_actual_R1_context':R1,'before_composite':'R3/d833 CACHE existing source; new product paths exact f6f/e191; not a direct whole-file patch on R23','frozen_parents':{str(p/'MANIFEST.json'):pin for p,pin in pins.items()},'source_paths':rows,'scope':['S11','S16','S18','S19','S20','S21','S22','S25'],'all_26_SOURCE_dispatch_wired_in_CACHE_only':True,'same_original_finite_case_Root_fixture_controller_180s':True,'source_adopted':False,'runtime':'UNRUN','qualifying':False,'independent_source_review_granted':False,'whole26_B6_or_phase_accepted':False,'static':{'AST_python_sources':len(static['source']),'checks':len(static['checks']),'normal_strict_Mypy':'GREEN','verdict':static['verdict'],'product_imports_or_tests_executed':False},'S19':'actual original CallCancel/InvocationSession/BrainLinkClient; real1001 fixture peer; original SO_PEERCRED stamp reused; synthetic dispatch/HELLO DATA no Core journal/account authority','S20':'actual1537MiB resident allocation wired against unchanged1536MiB RSS cap/TERM5; fresh native cgroup/headroom checks wired but UNRUN; no allocation on Windows','S22':'private READY+EXEC_FAILED only actual target execve OSError, typed denial; original actual child wait/cleanup; generic postREADY/preexec remain FAILED','R23_security_scope':'R2/R23 immutable and orthogonal; whole R234 contextual source union pending, full actual types must be scanned before projection','patch':{'path':patch_name,'sha256':sha(patch),'apply_byte_matches':len(matches),'inverse_check':'GREEN'},'no_tracked_source_runtime_native_SSH_vendor_signin_paid_RouterOS_or_deletion':True,'remaining':['contextual R23+R4 union preserving actuale191/Role22/FDregression and T1/T7','expanded P6/Root source lease and same integrated source review','official full pre-gate/tool-selected B and required file-I/O A/all affected importers','actual original native test2 whole26 within unchanged180s plus actual router load/headroom/clean receipt','other B6 controls/sign-in/orphans/account authority/SafeBox ACK','wholePhase7/project17/fulltrain/merge/release/deploy'],'artifacts':{name:{'sha256':sha((HERE/name).read_bytes()),'bytes':(HERE/name).stat().st_size} for name in artifacts}}
dump('MANIFEST.json',manifest)
for p,pin in pins.items():assert sha((p/'MANIFEST.json').read_bytes())==pin
print(json.dumps({'manifest':str(HERE/'MANIFEST.json'),'sha256':sha((HERE/'MANIFEST.json').read_bytes()),'patch_sha256':sha(patch),'source_paths':len(source),'static_sources':len(static['source']),'checks':len(static['checks']),'apply_byte_matches':len(matches),'archive_members':len(artifacts)-2,'runtime':'UNRUN'},indent=2))
