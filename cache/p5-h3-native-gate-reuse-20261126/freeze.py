from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='78109c7909dea5730de54479b8e6067b9d935f5c'
REL='tests/unit/service/paper_gate_native_controls.py'
ART=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-current-tls-bootstrap-build-01a20b61/v1/artifacts')
sha=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def write(name,data):(OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
new=(OUT/'candidate'/REL).read_bytes();tree=ast.parse(new)
assert not (ROOT/REL).exists()
patch=''.join(difflib.unified_diff([],new.decode().splitlines(keepends=True),fromfile='/dev/null',tofile='b/'+REL))
inverse=''.join(difflib.unified_diff(new.decode().splitlines(keepends=True),[],fromfile='a/'+REL,tofile='/dev/null'))
(OUT/'candidate.patch').write_text(patch,encoding='utf-8',newline='\n')
(OUT/'inverse.patch').write_text(inverse,encoding='utf-8',newline='\n')
checks=[]
for extra,name in [([], 'candidate.patch'),(['--directory',str((OUT/'candidate').relative_to(ROOT)).replace('\\','/')],'inverse.patch')]:
    args=['git','apply','--check',*extra,str(OUT/name)];p=subprocess.run(args,cwd=ROOT,capture_output=True)
    assert p.returncode==0,p.stderr.decode()
    checks.append({'args':args,'exit':p.returncode,'read_only':True})
write('patch-check.json',checks)
shared=[]
for rel in ['scripts/linux_gate.py','scripts/linux_si9_root_control.py']:
    raw=git('show',BASE+':'+rel)
    assert git('show','HEAD:'+rel)==raw and (ROOT/rel).read_bytes()==raw
    shared.append({'path':rel,'before_sha256':sha(raw),'candidate_sha256':sha(raw),'changed':False})
wheel=ART/'trader_safebox_bootstrap-0-py3-none-any.whl'
source_raw=(ART/'source.json').read_bytes();source=json.loads(source_raw)
assert sha(wheel.read_bytes())=='26282d6546a4f1b76d8296f758324d670386e39a36a6206f689727a446db78ca'
assert sha(source_raw)=='255bd28fda26e595f165269ea1e387ed1014c9f5b4a1d381786ad08f001f4990'
terminal=json.loads((ART/'TERMINAL.json').read_text())
assert terminal['source_head']=='2d850c3e4bd4969f5de2d05129fb5c458cdfa300'
different=[];locked_contracts=[]
base_paths=set(git('ls-tree','-r','--name-only',BASE,'src/trader_safebox').decode().splitlines())
with zipfile.ZipFile(wheel) as z:
    assert z.testzip() is None
    for name,row in source['files'].items():
        raw=z.read(name)
        assert sha(raw)==row['sha256'] and len(raw)==row['size']
        current=git('show',BASE+':src/'+name) if 'src/'+name in base_paths else None
        if current is None or sha(current)!=row['sha256']:
            different.append({'path':'src/'+name,'locked_sha256':row['sha256'],'current_base_sha256':None if current is None else sha(current),'missing_from_base':current is None})
    for name,subjects in [
        ('trader_safebox/sbx.py',{'Layout','default_seams','serve','_run','_listeners'}),
        ('trader_safebox/gate/verbs.py',{'GateRead'}),
        ('trader_safebox/gate/server.py',{'Listener','UnreachableVenues','protect'}),
    ]:
        raw=z.read(name);text=raw.decode();t=ast.parse(text)
        locked_contracts.append({'wheel_member':name,'sha256':sha(raw),'definitions':[
            {'name':n.name,'line':n.lineno,'end_line':n.end_lineno,'AST_sha256':sha(dump(n).encode()),'source':ast.get_source_segment(text,n)}
            for n in t.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in subjects
        ]})
assert len(different)==33 and len(source['files'])==170
write('locked-P6-contracts.json',locked_contracts)
write('artifact-comparison.json',{
    'root_base':BASE,'locked_build':terminal['source_head'],'wheel':str(wheel),
    'wheel_sha256':sha(wheel.read_bytes()),'source_json_sha256':sha(source_raw),
    'wheel_source_members_verified':170,'mismatch_count':len(different),'differences':different,
    'conclusion':'Valid actual locked P6 artifacts are not the current Root source cohort. No source-identity or current-producer check is waived, and no artifact is relabeled current.',
})
write('ADOPTION_HOLD.json',{
    'status':'ADOPTION_HOLD_SHARED_ARTIFACT_AND_CALLER_HOOK_NOT_IMPLEMENTED',
    'owner':'Root P5 owns component; linux_gate.py remains P6-owned; linux_si9_root_control.py remains limited P7 lease, not returned.',
    'first_concrete_predicate':'linux_gate._role_fresh_artifacts requires producer.source_head/archive/inventory/inputs match exact current committed source. Locked BUILD2d850 wheel26282/source255bd differs33/170 from Root78109; original API does not declare those independent cohorts.',
    'prohibited_workaround_not_written':'No bypass branch, no old-wheel extraction/install to evade current producer check, no pip/rebuild, no new Root workflow or shared tracked write.',
    'owner_resolution_required':'Existing source owner must provide/admit an explicit independently bound bootstrap2d850 + current Core/App cohort contract, or the required matching producer input. Formal P6 closure is not required.',
    'remaining_actual_caller_facts':[
        'Existing original cached App venv marker/key/interpreter must be verified and reused; availability was not queried on target and no build is attempted.',
        'Existing _RolePrefixes/fence must own fresh /run/trader-sbox and source-readable Core + exact locked package directories before ServiceSpec startup. Existing prefix list excludes /run/trader-sbox.',
        'Existing original outer timerFD3/flock/children/retirement must own this component; its metadata15 oracle/grammar remain unchanged and separate.',
    ],
    'callable_ready':'run_native_gate_controls(actual_installed_image_module, verified_existing_app_python, original_role_timer_fd) is complete source for the admitted context. It must not be run manually or called using fake IMAGE/Role/policy facts.',
    'acceptance':'None; no native runtime, active slot, checkpoint, CP4, native financial or phase credit.',
})
held=[]
for name,subjects in [
    ('src/trader/sys/service/sbox_channel.py',{'NativeImageChannelProfile','NativeReadOpener','_PurposeLink','_fixed_policy_read'}),
    ('src/trader/adapters/base/sbox_verbs.py',{'SboxGateReader','GateReadRequest','VerbRefusedError'}),
    ('deploy/router/supervisor.py',{'ServiceSpec','_fork_exec','_child_exec'}),
    ('deploy/router/supervisor_image.py',{'_ImageChannelPolicy','_channel_native','_prepare_role','_role_live','load_kernel'}),
    ('scripts/linux_gate.py',{'_role_fresh_artifacts','_role_prepare_courier','router_role_inner_main','_RootRoleFence'}),
    ('scripts/linux_si9_root_control.py',{'run_installed_role','_RolePrefixes','_RoleChildren','_role_cleanup','_metadata_oracle_case'}),
]:
    raw=git('show',BASE+':'+name);t=ast.parse(raw)
    held.append({'path':name,'before_sha256':sha(raw),'definitions':[
        {'name':n.name,'line':n.lineno,'end_line':n.end_lineno,'AST_sha256':sha(dump(n).encode())}
        for n in t.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in subjects
    ]})
write('source-basis.json',held)
write('source-proof.json',{
    'scope':'CODE-only real OS peer/policy/read transport prerequisite, honest NOT_READY(KEY_MISSING)',
    'actual_server':'After ServiceSpec UID1010 drop, actual locked sbx.Layout/default_seams/serve performs original selftest/protect and Listener/ConnectionHandler/GateRead construction. No root.sock maintenance alias, active-slot init, ready=True flag or fabricated outcome.',
    'actual_client':'Under actual Core1001, canonical build_settings(valid_bootstrap) + SystemClock + NativeImageChannelProfile + NativeReadOpener(purpose=gate.read) + SboxGateReader. Original policy file/OS endpoint/SO_PEERCRED checks, timeout values and physical retained cleanup are unchanged.',
    'negative_controls':['Actual ordinary1000 via fixed setpriv, no manufactured ServiceSpec UID entry; real profile refusal at CONNECT/PROTOCOL','SAME live Core reader/profile remains alive while actual publisher.close withdraws policy; public R barrier permits its subsequent original read, which must refuse','Same real read-purpose link receives canonical gate.write frame and raises exact original SBOX_READ_PURPOSE_REFUSED before original StreamLink.send; source boundary is unchanged, no underlying send spy/fake link'],
    'lifetime':'Root imports stdlib shell only. Actual installed image._prepare_role/_role_live/load_kernel/_ImageChannelPolicy and native ServiceSpec/_fork_exec are reused; pidfds/signals/waitpid and independent real close attempts; only original outer timerFD is observed, no new timer or budget increase. Child fd3 carries public one-byte coordination only, no key or policy/approval authority.',
    'held':'H2 qualified200/pair/filled/recovery, PFS/risk/product, both shared scripts and metadata15 bodies unchanged; no author runtime/SSH/RouterOS/provider/secret effects.',
    'limits':'No official entry hook claimed executable against mismatched artifacts. Shared hook explicitly ADOPTION_HOLD per Root decision. Exact real before-byte purpose refusal follows original source branch, not an instrumented wire-byte count.',
})
result=json.loads((OUT/'static03/result.json').read_text());assert result['exit']==0
ruff=json.loads((OUT/'static03/ruff.json').read_text());assert len(ruff)==1 and ruff[0]['Ruff_exit']==0 and ruff[0]['sha256']==sha(new)
(OUT/'lesson.txt').write_text('An actual Core1001/Sbox1010 Gate-read transport prerequisite can return truthful NOT_READY(KEY_MISSING); it must not be upgraded to active-slot/CP4 acceptance. Validate the actual locked package contracts, not merely same-named current source. A valid old wheel whose source differs33/170 cannot silently satisfy the existing exact-current producer contract. Preserve that refusal and return independent executable controls plus a precise owner adoption hold.\n',encoding='utf-8')
manifest={
    'status':'IMMUTABLE_NATIVE_GATE_CONTROL_CODE_STATIC_PASS_SHARED_HOOK_ADOPTION_HOLD_RUNTIME_UNRUN',
    'base':BASE,'head_at_freeze':git('rev-parse','HEAD').decode().strip(),
    'file':{'path':REL,'before_sha256':None,'candidate_sha256':sha(new),'candidate':str(OUT/'candidate'/REL),'new':True},
    'shared_scripts':shared,'shared_hunks':0,'test_native_recon_adoption_changes':0,
    'patch':{'path':str(OUT/'candidate.patch'),'sha256':sha((OUT/'candidate.patch').read_bytes())},
    'inverse':{'path':str(OUT/'inverse.patch'),'sha256':sha((OUT/'inverse.patch').read_bytes())},
    'static':{'AST':'PASS1','Ruff':'PASS1','strict_Mypy':'PASS1','raw':str(OUT/'static03'),'owned_source_mirror_and_cache_removed':True},
    'runtime':'UNRUN_BY_AUTHOR. Root owns contextual owner adoption/review and official runtime; no official native caller invoked against known mismatched inputs.',
    'normal_sync':'Root pre-task10641 invoked before source claim; TERMINAL1 LOCK_HELD per coordinator. No duplicate sync/watcher/override/retry.',
    'tracked_edits':0,'product_changes':0,'new_framework_or_authority':False,'evidence':[],
}
for name in ['patch-check.json','locked-P6-contracts.json','artifact-comparison.json','ADOPTION_HOLD.json','source-basis.json','source-proof.json','lesson.txt','static03/ruff.json','static03/result.json','static03/mypy-plan.json','static03/mypy.stdout','static03/mypy.stderr']:
    manifest['evidence'].append({'path':str(OUT/name),'sha256':sha((OUT/name).read_bytes())})
write('manifest.json',manifest)
archive=OUT/'NATIVE-GATE-CONTROL-CODE.zip'
members=['manifest.json','candidate.patch','inverse.patch','candidate/'+REL,*[str(Path(row['path']).relative_to(OUT)).replace('\\','/') for row in manifest['evidence']]]
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for name in members:z.write(OUT/name,name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert all(z.read(name)==(OUT/name).read_bytes() for name in members)
delivery={'manifest':str(OUT/'manifest.json'),'manifest_sha256':sha((OUT/'manifest.json').read_bytes()),'zip':str(archive),'zip_sha256':sha(archive.read_bytes()),'members':len(members),'CRC_and_bytes_verified':True}
write('DELIVERY.json',delivery)
print(json.dumps(delivery,indent=2))
