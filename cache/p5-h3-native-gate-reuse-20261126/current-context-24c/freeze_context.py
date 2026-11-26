from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='c3ce67b4399faca2453dde6c544c482359682095'
P6='e9f4821e4ac92dca2b56e7210bcab0f3e0d957b9'
FILES=['scripts/linux_gate.py','scripts/linux_si9_root_control.py','scripts/linux_trade_portal_data.py','tests/unit/service/paper_gate_native_controls.py','tests/unit/scaffold/test_linux_gate_router.py','tests/unit/scaffold/test_linux_si9_root_control.py']
RELEASE=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-critical-executor-01a20b61/v1/h3-contextual-return-to-p5-20261126/RELEASE.json')
SOURCE5=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-h3-gate-read-adoption-01a20b61/v1/source5.patch')

def sha(data): return hashlib.sha256(data).hexdigest()
def git(*args): return subprocess.check_output(['git',*args],cwd=ROOT)
def write(name,body):
    path=OUT/name
    assert not path.exists(),name
    path.write_text(json.dumps(body,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
def defs(raw):
    out={}
    def walk(body,prefix=''):
        for node in body:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                out[prefix+node.name]=node
                if isinstance(node,ast.ClassDef):walk(node.body,prefix+node.name+'.')
    walk(ast.parse(raw).body)
    return out
def same(a,b):return ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)

rows=[];patch=[];inverse=[];definitions={}
head=git('rev-parse','HEAD').decode().strip()
assert not git('status','--porcelain','--',*FILES)
for name in FILES:
    prior=OUT/'before'/name
    old=prior.read_bytes() if prior.exists() else None
    new=(OUT/'candidate'/name).read_bytes()
    if old is not None:
        assert old==git('show',BASE+':'+name)==git('show',head+':'+name),name
        a,b=defs(old),defs(new)
        held=[key for key in a if same(a[key],b[key])]
        definitions[name]={'held_original_AST_count':len(held),'held_original_AST':held,'changed_original_AST':[key for key in a if key not in held],'added_AST':sorted(b.keys()-a.keys())}
    else:
        assert not git('ls-files','--',name),name
    left=[] if old is None else old.decode().splitlines(keepends=True)
    right=new.decode().splitlines(keepends=True)
    patch+=difflib.unified_diff(left,right,fromfile='/dev/null' if old is None else 'a/'+name,tofile='b/'+name)
    inverse+=difflib.unified_diff(right,left,fromfile='a/'+name,tofile='/dev/null' if old is None else 'b/'+name)
    rows.append({'path':name,'before_sha256':None if old is None else sha(old),'candidate_sha256':sha(new),'candidate':str(OUT/'candidate'/name),'new':old is None})

assert rows[2]['candidate_sha256']=='bff2f9abf117887947d2156df6bf65debf0f7faa836a04b05de3623b407cf548'
assert rows[3]['candidate_sha256']=='c55c20ec289242c6b2bee0a70992337269e07f8a999345dae951bf9d0b81bf35'
assert sha(SOURCE5.read_bytes())=='49532fa59a2e78156fe094afe23bd02eb0c91e5b9edf5d46b2c0ae042cea3650'
source6=defs((OUT/'source-basis/scripts/linux_si9_root_control.py').read_bytes())
current=defs((OUT/'candidate/scripts/linux_si9_root_control.py').read_bytes())
exact=['_role_gate_data','_role_gate_cohort','_role_gate_copy','_gate_read_oracle','_role_gate_window_retire','_role_uid_preabsence']
for name in exact: assert same(source6[name],current[name]),name
test='test_gate_cohort_actual_owned_fd_handoff_and_primary_survive_close_failure'
assert same(defs((OUT/'source-basis/tests/unit/scaffold/test_linux_si9_root_control.py').read_bytes())[test],defs((OUT/'candidate/tests/unit/scaffold/test_linux_si9_root_control.py').read_bytes())[test])
portal=defs((OUT/'source-basis/scripts/linux_trade_portal_control.py').read_bytes())['valid_data_window']
copied=defs((OUT/'candidate/scripts/linux_gate.py').read_bytes())['_role_gate_valid_data_window']
portal.name=copied.name
assert same(portal,copied)
before_ctrl=defs((OUT/'before/scripts/linux_si9_root_control.py').read_bytes())
held=['_OwnedPrefix','_RoleChildren','_role_retire_prefixes','_role_source_census','_role_package_census','_role_install','_role_copy_cohort','_role_oracle','_metadata_oracle','_metadata_oracle_case','_metadata_retirement']
for name in held: assert same(before_ctrl[name],current[name]),name

host_old=(OUT/'before/scripts/linux_gate.py').read_text(encoding='utf-8')
host_new=(OUT/'candidate/scripts/linux_gate.py').read_text(encoding='utf-8')
start='    raw = _role_host_artifact(packet / "ARTIFACT_PACKET.json", 2 * 1024 * 1024)'
old_tail=host_old[host_old.index(start,host_old.index('def _role_fresh_artifacts(')):host_old.index('\n\ndef _role_pack_inputs(')]
new_tail=host_new[host_new.index(start,host_new.index('def _role_fresh_artifacts(')):host_new.index('\n\ndef _role_gate_current_packet(')]
assert old_tail==new_tail
old_host_defs=defs((OUT.parent/'caller-current-82/candidate/scripts/linux_gate.py').read_bytes())
new_host_defs=defs(host_new.encode())
assert same(old_host_defs['_role_gate_current_packet'],new_host_defs['_role_gate_current_packet'])
assert same(old_host_defs['_root_role_cached_app'],new_host_defs['_root_role_cached_app'])
router_before=defs((OUT/'before/tests/unit/scaffold/test_linux_gate_router.py').read_bytes())
router_after=defs((OUT/'candidate/tests/unit/scaffold/test_linux_gate_router.py').read_bytes())
changed_router=[key for key in router_before if not same(router_before[key],router_after[key])]
assert changed_router==['test_the_router_commands_take_the_target_and_default_to_test']
old_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(router_before[changed_router[0]]) if isinstance(n,ast.Assert)]
new_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(router_after[changed_router[0]]) if isinstance(n,ast.Assert)]
assert all(row in new_asserts for row in old_asserts)

proof={'base':BASE,'P6_tested':P6,'first_apply_check':{'exit':1,'meaning':'Measured contextual refusal: source5 assumes newer P6 base, missing linux_gate_precondition.py, DATA module and portal wrapper. No direct application or whole-file import.'},'definitions':definitions,
       'exact_P6_new_SI9_functions':exact,'pure_external_validator':'Exact finished valid_data_window AST, only function name changed; actual literals DATA_ENTRY_LIMIT=256/NAMESPACE_ID_FIELDS=2.',
       'own_FD_test':'Exact P6 function/decorator AST, with required stat import; all original SI9 test definitions held.',
       'existing_router_context':{'changed_definition':changed_router,'all_original_assertions_held':True,'addition':'Same parser/RouterJob actual closed Gate-read registration targeted to test3; no absent109k precondition module copied.'},
       'original_native_guard_AST_held':held,'original_fresh_artifact_guard_tail_byte_held':sha(old_tail.encode()),
       'host_producer':'Exact original approved f1ce/9a HOST pre-SSH current producer and cached-App selectors held. ORIGINAL current builder output equivalence + current full Git archive/inventory/input/target/hash guard required. Raw82 original immutable/separate; no native/frozen source mutation/manual-ready step.',
       'contextual_preconditions':{'credentials_container_version':'Original current router_role_inner_main this_target_problems + native Role root/arch/version guards held.','prefixes':'Original _RolePrefixes original Root ancestor and all-destination preabsence checks; add only Gate runtime and metadata prefix.','capabilities':'Actual original DATA retirement_capabilities verifies CAP_CHOWN/native ABI; original actual CapEff fact verifies CAP_KILL before DATA effects.','UIDs':'Exact P6 parameterized default1010 helper; actual1000/1001/1010 absence before DATA capture/activation.','restoration':'Original DataWindow fixed/activate/before-anchor/report/prove_restored; original single cleanup2, restore only after actual child retirement, independent FD close; no new time budget.'},
       'timers':{'original_operation_seconds':180,'original_single_cleanup_seconds':2,'increased':False},
       'absent_dependency_resolution':'Direct original DATA helper through current official _root_role_module and exact SI9 loader. No Portal framework or precondition framework import.',
       'DATA_helper_byte_held':rows[2]['candidate_sha256'],'c55_helper_byte_held':rows[3]['candidate_sha256'],
       'scope':'Actual UID1010 handler/Core1001 read NOT_READY(KEY_MISSING), ordinary1000 refusal, policy withdrawal refusal, read-purpose write refusal; metadata15 separate; no activeSlot/CP4/current wholeH3/phase claim.'}
write('contract-proof.json',proof)
(OUT/'contextual.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
(OUT/'inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='\n')
checks=[]
for kind,args in [('forward',['git','apply','--check',str(OUT/'contextual.patch')]),('inverse_owned_candidate',['git','apply','--check','--directory='+(OUT/'candidate').relative_to(ROOT).as_posix(),str(OUT/'inverse.patch')])]:
    p=subprocess.run(args,cwd=ROOT,capture_output=True)
    checks.append({'kind':kind,'exit':p.returncode,'stdout':p.stdout.decode(errors='replace'),'stderr':p.stderr.decode(errors='replace')})
    assert p.returncode==0,checks[-1]
write('patch-checks.json',checks)
statics=json.loads((OUT/'static02/result.json').read_bytes())
ruff=json.loads((OUT/'static02/ruff.json').read_bytes())
assert statics['exit']==0 and len(ruff)==6
for row in ruff:assert row['Ruff_exit']==row['format_exit']==0 and row['sha256']==sha((OUT/'candidate'/row['path']).read_bytes())
manifest={'status':'IMMUTABLE_CONTEXTUAL_SOURCE6_STATIC_GREEN_ROOT_ADOPTION_PENDING_DATA_RELEASE_RUNTIME',
          'base':BASE,'current_head_at_freeze':head,'files':rows,
          'released_source5':{'path':str(RELEASE),'sha256':sha(RELEASE.read_bytes()),'original_patch_sha256':sha(SOURCE5.read_bytes()),'tested':P6,'B173_archive_sha256':'1dc63b0cdecabe9a69765c27a306fffb27446a05d5269e8e0f88325a9dec2415','review':'ac2623b9389283777c46740d84e4f445d7307e12e89c0563f9915a9f4560a54e'},
          'coordinator_contextual_design':'Approved direct unchanged DATA helper + pure validator + actual parameterized UID/OS guards + existing router test adaptation, replacing absent P6 framework dependencies. DATA tracked release separately pursued by Root; CACHE scope authorized now.',
          'patch':{'path':str(OUT/'contextual.patch'),'sha256':sha((OUT/'contextual.patch').read_bytes())},'inverse':{'path':str(OUT/'inverse.patch'),'sha256':sha((OUT/'inverse.patch').read_bytes())},
          'proof':{'path':str(OUT/'contract-proof.json'),'sha256':sha((OUT/'contract-proof.json').read_bytes())},
          'static':{'AST':'PASS6','stdin_Ruff':'PASS6','strict_Mypy':'PASS6','format_AST_held':True,'path':str(OUT/'static02'),'owned_mirror_cache_removed':statics['owned_mypy_cache_removed'] and statics['owned_static_source_removed']},
          'runtime':'UNRUN_BY_AUTHOR; no tests/builder/SSH/native/RouterOS/install/production effects. P6 B173 and C0 remain prior evidence, not contextual union qualification.',
          'adoption':'Root owns HANDOFF/actual DATA release/contextual tracked adoption/PG/runtime; current shared source surrounding bodies held, no whole P6 copying or stop-consumer source edits.',
          'tracked_edits':0,'sync':'Explicit coordinator task forbids author sync; no sync/lock/config action.'}
write('manifest.json',manifest)
delivery={'manifest':str(OUT/'manifest.json'),'manifest_sha256':sha((OUT/'manifest.json').read_bytes()),'patch':str(OUT/'contextual.patch'),'patch_sha256':sha((OUT/'contextual.patch').read_bytes()),'inverse_sha256':sha((OUT/'inverse.patch').read_bytes()),'static':'GREEN6','status':manifest['status'],'ZIP':'Not created, per coordinator minimal-delivery instruction.'}
write('DELIVERY.json',delivery)
print(json.dumps(delivery,indent=2))
