from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,stat,subprocess,uuid
R=Path('C:/Users/NSDAA/CRYPTO');TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env)
meta=(TA/'PR203_CANONICAL_ADOPTION_METADATA_20261117.json').read_bytes();assert sha(meta)=='a62b29c8de8a864b562ff9cb23dda2077c677295768f1e631e5a53fa4d1550de';m=json.loads(meta)
assert git('rev-parse','HEAD').decode().strip()==m['head']=='534302c05573c085b86f78b4ba46bd2aa327ba3b'
assert git('symbolic-ref','--quiet','HEAD').decode().strip()=='refs/heads/main'
index={}
for v in git('ls-files','-s','-z').split(b'\0'):
    if not v:continue
    f,n=v.split(b'\t',1);mode,oid,stage=f.decode().split();assert stage=='0';index[n.decode('utf-8')]={'mode':mode,'oid':oid}
tree={}
for v in git('ls-tree','-r','-z','HEAD').split(b'\0'):
    if not v:continue
    f,n=v.split(b'\t',1);mode,kind,oid=f.decode().split();assert kind=='blob';tree[n.decode('utf-8')]={'mode':mode,'oid':oid}
assert index==tree and [n for n,row in index.items() if row['oid']=='007735c8c2f6a76bc7e5788597dbf8b32228b47f']==['deploy/router/bootstrap.example.toml']
root=R.resolve(strict=True);gdir=Path(m['gitdir']).resolve(strict=True);source_parent=Path(m['source_parent']).resolve(strict=True)
assert gdir==root/'.git' and source_parent==root/'deploy/router'
base=gdir/'local-opaque-recovery'
base.mkdir(exist_ok=True);assert base.resolve(strict=True).is_relative_to(gdir)
recovery=base/('root-pr203-20261117-'+uuid.uuid4().hex);recovery.mkdir(exist_ok=False)
assert recovery.resolve(strict=True).is_relative_to(gdir)
known=recovery/'known-source-before';known.mkdir()
safe={}
for name in ['docs/HANDOFF.md','tests/unit/deploy/test_wrappers_static.py']:
    row=index[name];assert row['oid']!='007735c8c2f6a76bc7e5788597dbf8b32228b47f'
    p=root/name
    try:
        sm=p.lstat()
    except FileNotFoundError:
        safe[name]={'state':'PREEXISTING_ABSENT_DELETION_INTENT','index':row};continue
    assert stat.S_ISREG(sm.st_mode) and not stat.S_ISLNK(sm.st_mode),name
    b=p.read_bytes();out=known/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(b)
    blob=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
    safe[name]={'state':'CLEAN' if blob==row['oid'] else 'PRESERVED_WORKING_WIP','index':row,'sha256':sha(b),'bytes':len(b),'backup':str(out)}
# Resolve ONLY parent directories. Never resolve/stat/hash/open either bootstrap leaf.
target_parent=recovery/'opaque/deploy/router';target_parent.mkdir(parents=True)
resolved_target_parent=target_parent.resolve(strict=True);assert resolved_target_parent.is_relative_to(gdir) and source_parent.is_relative_to(root)
source=source_parent/'bootstrap.example.toml';target=resolved_target_parent/'bootstrap.example.toml'
assert source.name==target.name=='bootstrap.example.toml'
try:
    os.rename(str(source),str(target))
    opaque={'state':'OPAQUE_LEAF_RENAMED_WITHOUT_BODY_STAT_OR_HASH','source':str(source),'recovery':str(target),'integrity':'ORIGINAL_BYTES_NOT_READ_OR_HASH_VERIFIED; atomic same-volume metadata preservation only'}
except FileNotFoundError:
    opaque={'state':'PREEXISTING_ABSENT_DELETION_INTENT','source':str(source),'recovery':None,'integrity':'ABSENT_RENAME_OUTCOME_ONLY_NO_STAT'}
assert git('rev-parse','HEAD').decode().strip()==m['head']
result={'at':datetime.now(timezone.utc).isoformat(),'status':'PREMERGE_CANONICAL_NAMED_BYTES_PRESERVED','main_held':m['head'],'index_stage0_equal_HEAD':True,'recovery_dir':str(recovery),'opaque_example':opaque,'safe_named_files':safe,'actual_private_bootstrap_toml':'UNTOUCHED_NO_STAT_BODY_HASH_RENAME','refs_changed':False,'no_generic_status_pull_sync':True,'next':'Root exact-head ordinary GitHub merge203 then verified metadata-only main/index adoption and known-public files, preserving safeWIP/deletion intent.'}
p=TA/'PR203_CANONICAL_PREMERGE_PRESERVATION_20261117.json';assert not p.exists();p.write_bytes(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));print(json.dumps(result),flush=True);print('RECEIPT',sha(p.read_bytes()),flush=True)
