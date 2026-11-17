"""Finite inert public scratch controls; no project PG/product imports."""
from pathlib import Path
from types import SimpleNamespace
import contextlib
import hashlib
import json
import os
import subprocess
import sys
import time

E=Path(__file__).parent.parent
source=E/'src/fast_source_fence.py';raw=source.read_bytes()
ns={'__name__':'inert_fast_fence','__file__':str(source),'__source_bytes__':raw}
exec(compile(raw,str(source),'exec'),ns)
rows=[];calls=[]
def passed(name):rows.append({'control':name,'pass':True})
def refused(name,fn):
 try:fn()
 except (RuntimeError,OSError,ValueError,KeyError):passed(name);return
 raise AssertionError('control did not bite: '+name)
def git(wt,*args,binary=False):
 calls.append(args)
 p=subprocess.run(['git','-C',wt,*args],capture_output=True,check=True)
 return p.stdout if binary else p.stdout.decode('utf-8',errors='replace')
def run(*args,cwd=None):return subprocess.run(args,cwd=cwd,capture_output=True,check=True).stdout

scratch=E/('control-public-git-'+sys.argv[1]);scratch.mkdir()
run('git','init','-b','main',str(scratch))
run('git','config','user.name','Public Control',cwd=scratch)
run('git','config','user.email','public@example.invalid',cwd=scratch)
(scratch/'public.txt').write_text('public control\n',encoding='utf-8')
run('git','add','public.txt',cwd=scratch);run('git','commit','-m','public',cwd=scratch)
head=git(str(scratch),'rev-parse','HEAD').strip()
run('git','update-ref','refs/remotes/origin/main',head,cwd=scratch)
policy=SimpleNamespace(wt=str(scratch),head=head,default=head,base=head,index=git(str(scratch),'ls-files','--stage','-z',binary=True))
Fence=ns['GitMetadataFence'];first=Fence(policy,git)
assert first.mode=='COMBINED_GIT_REFS';passed('configured_repository_combined_current_git_refs')
def drift(label,path,new):
 old=path.read_bytes() if path.exists() else None
 fence=Fence(policy,git)
 try:
  path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(new)
  refused(label,fence.check)
 finally:
  if old is None:path.unlink()
  else:path.write_bytes(old)
drift('symbolic_HEAD_changed',scratch/'.git/HEAD',b'ref: refs/heads/other\n')
drift('loose_HEAD_target_changed',scratch/'.git/refs/heads/main',b'0'*40+b'\n')
drift('origin_loose_changed',scratch/'.git/refs/remotes/origin/main',b'1'*40+b'\n')
drift('packedrefs_appears_unrelated',scratch/'.git/packed-refs',b'# pack-refs with: peeled\n'+head.encode()+b' refs/heads/unrelated\n')
drift('raw_index_truncated',scratch/'.git/index',b'DIRC')
drift('worktree_commondir_appears',scratch/'.git/commondir',b'../other\n')
drift('splitindex_appears',scratch/'.git/sharedindex.'+('a'*40) if False else scratch/'.git/sharedindex.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',b'public')
drift('reftable_appears',scratch/'.git/reftable',b'public')

# Packed-only origin: absence is sealed, so new loose publication is detected.
run('git','pack-refs','--all',cwd=scratch)
fence=Fence(policy,git)
origin=scratch/'.git/refs/remotes/origin/main';assert not origin.exists()
origin.parent.mkdir(parents=True,exist_ok=True);origin.write_text(head+'\n',encoding='utf-8')
refused('missing_origin_loose_appears',fence.check);origin.unlink()
fence=Fence(policy,git);packed=scratch/'.git/packed-refs';old=packed.read_bytes();packed.write_bytes(old+b'\n')
refused('packedrefs_existing_changed',fence.check);packed.write_bytes(old)

# An ordinary configured Git repo remains original semantic queries, never a
# stat-only config cache. Config body is never opened by the helper.
fence=Fence(policy,git);counter=len(calls)
for _ in range(3):
 assert fence.query(policy.wt,'rev-parse','HEAD')==head+'\n'
 assert fence.query(policy.wt,'rev-parse','origin/main')==head+'\n'
 assert fence.query(policy.wt,'ls-files','--stage','-z',binary=True)==policy.index
assert len(calls)==counter+3;passed('configured_three_fences_three_combined_git_queries')

# Direct mode needs absent config and explicitly disabled system/global config.
config=scratch/'.git/config';saved_config=config.read_bytes();config.unlink()
env=dict(os.environ)
os.environ['GIT_CONFIG_NOSYSTEM']='1';os.environ['GIT_CONFIG_GLOBAL']=str(scratch/'absent-global')
try:
 fence=Fence(policy,git);assert fence.mode=='COMBINED_GIT_REFS';passed('combined_healthy_no_config')
 count=len(calls)
 for _ in range(20):
  assert fence.query(policy.wt,'rev-parse','HEAD')==head+'\n'
  assert fence.query(policy.wt,'rev-parse','origin/main')==head+'\n'
  assert fence.query(policy.wt,'ls-files','--stage','-z',binary=True)==policy.index
 assert len(calls)==count+20;passed('twenty_fences_twenty_real_ref_queries')
 config.write_bytes(saved_config);refused('absent_config_creation_refused',fence.check);config.unlink()
 os.environ['FAST_INERT_ENV_CHANGED']='1';refused('environment_change_refused',fence.check)
 del os.environ['FAST_INERT_ENV_CHANGED']
finally:
 os.environ.clear();os.environ.update(env);config.write_bytes(saved_config)

# Linked-worktree paths are Git-resolved; no independent checkout is a product.
linked=E/('control-public-linked-'+sys.argv[1])
run('git','worktree','add','--detach',str(linked),head,cwd=scratch)
lp=SimpleNamespace(wt=str(linked),head=head,default=head,base=head,index=git(str(linked),'ls-files','--stage','-z',binary=True))
linked_fence=Fence(lp,git);assert linked_fence.gitdir!=linked_fence.common
passed('linked_worktree_gitdir_common_resolved')
drift('gitfile_relationship_changed',linked/'.git',b'gitdir: missing\n') if False else None
gitfile=linked_fence.gitdir/'gitdir';before=gitfile.read_bytes()
try:
 gitfile.write_bytes(b'missing\n')
 refused('linked_reverse_gitdir_changed',linked_fence.check)
finally:gitfile.write_bytes(before)

# Fixed real public provider validates once/start and fully/end. No data or
# historical protected source is created; only published inert metadata exists.
provider_path=E/'src/historical_blob_fact.py';pr=provider_path.read_bytes();provider={'__name__':'fixed_inert','__file__':str(provider_path)}
exec(compile(pr,str(provider_path),'exec'),provider)
fact=ns['FixedProviderFence'](provider);provider['validate']=fact.fast_validate
fact.check();assert provider['fact'](provider['OID'])==(provider['RAW_SHA256'],475);passed('fixed_provider_fact_original_semantics')
for name in fact.data:
 path=E/'data'/name;old=path.read_bytes();bad=bytes([old[0]^1])+old[1:]
 try:path.write_bytes(bad);refused('same_size_data_tamper_'+name,fact.check)
 finally:path.write_bytes(old)
 fact.check()
path=E/'data'/next(iter(fact.data));old=path.read_bytes();missing=path.with_suffix('.held')
path.rename(missing)
try:refused('fixed_data_missing',fact.check)
finally:missing.rename(path)
old_read=ns['_file']
def fail_read(path,**kw):raise PermissionError('inert read denial')
ns['_file']=fail_read
try:refused('fixed_data_read_error',fact.check)
finally:ns['_file']=old_read
old=provider_path.read_bytes();provider_path.write_bytes(old+b'\n')
try:refused('provider_code_tamper',fact.check)
finally:provider_path.write_bytes(old)
provider['validate']=fact.validate_original;provider['validate']();passed('provider_end_full_validation')
result={'status':'PASS_INERT_PUBLIC_SCRATCH_ONLY','controls':rows,'git_calls':len(calls),'helper_sha256':hashlib.sha256(raw).hexdigest(),'no_product_or_project_PG':True}
(E/'FAST_CONTROLS_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(result['status'],len(rows))
