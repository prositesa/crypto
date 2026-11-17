from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,stat,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=TA/'pr203-verified-merge-20261117-v1';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest();OLD='534302c05573c085b86f78b4ba46bd2aa327ba3b';NEW='ca17c2cd193bcecc2613697f897cb3c145985f14';TREE='7c00013692b7c00adfcf2ff257a89d318a992f7d'
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env)
def entries(ref):
    result={}
    for v in git('ls-tree','-r','-z',ref).split(b'\0'):
        if not v:continue
        f,n=v.split(b'\t',1);mode,kind,oid=f.decode().split();assert kind=='blob';result[n.decode('utf-8')]={'mode':mode,'oid':oid}
    return result
def indexrows():
    result={}
    for v in git('ls-files','-s','-z').split(b'\0'):
        if not v:continue
        f,n=v.split(b'\t',1);mode,oid,stage=f.decode().split();assert stage=='0';result[n.decode('utf-8')]={'mode':mode,'oid':oid}
    return result
raw=(D/'RESULT.json').read_bytes();assert sha(raw)=='b0e7a52aa663d3dab561d70ce9876663659484c5ba1fd8da978917452ec4252a';assert json.loads(raw)['merge_commit']==NEW
raw=(TA/'PR203_CANONICAL_PREMERGE_PRESERVATION_20261117.json').read_bytes();assert sha(raw)=='8ce8876883afcf671b56b54a2b04cbbd9d7ca799b8c6c557ff2f5fc57735bf57';preserved=json.loads(raw);recovery=Path(preserved['recovery_dir']);root=R.resolve(strict=True);assert recovery.resolve(strict=True).is_relative_to(root/'.git')
assert git('symbolic-ref','--quiet','HEAD').decode().strip()=='refs/heads/main'
assert git('rev-parse','HEAD').decode().strip() in (OLD,NEW)
subprocess.run(['git','-c','core.fsmonitor=false','fetch','--no-tags','--no-recurse-submodules','origin',NEW],cwd=R,env=env,check=True)
old=entries(OLD);new=entries(NEW);assert git('rev-parse',NEW+'^{tree}').decode().strip()==TREE
assert len(new)==2487 and all(row['oid']!='007735c8c2f6a76bc7e5788597dbf8b32228b47f' for row in new.values()) and 'deploy/router/bootstrap.toml' not in new
changed=[n for n in sorted(set(old)|set(new)) if old.get(n)!=new.get(n)];assert changed==['deploy/router/bootstrap.example.toml','docs/HANDOFF.md','tests/unit/deploy/test_wrappers_static.py']
assert indexrows() in (old,new)
subprocess.run(['git','merge-base','--is-ancestor',OLD,NEW],cwd=R,env=env,check=True)
known={}
# New tree NAME/OID fence precedes ALL new public blob access.
for name in changed:
    row=new[name];assert row['oid']!='007735c8c2f6a76bc7e5788597dbf8b32228b47f'
    b=git('cat-file','blob',row['oid']);assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==row['oid'];known[name]=b
current_safe={}
for name in ['docs/HANDOFF.md','tests/unit/deploy/test_wrappers_static.py']:
    p=root/name
    try:s=p.lstat()
    except FileNotFoundError:current_safe[name]=None;continue
    assert stat.S_ISREG(s.st_mode) and not stat.S_ISLNK(s.st_mode);current_safe[name]=p.read_bytes()
current=git('rev-parse','refs/heads/main').decode().strip()
if current==OLD:subprocess.run(['git','update-ref','refs/heads/main',NEW,OLD],cwd=R,env=env,check=True)
else:assert current==NEW
if indexrows()==old:subprocess.run(['git','-c','core.fsmonitor=false','read-tree',NEW],cwd=R,env=env,check=True)
assert indexrows()==new and git('rev-parse','HEAD').decode().strip()==NEW
origin=git('rev-parse','refs/remotes/origin/main').decode().strip()
if origin==OLD:subprocess.run(['git','update-ref','refs/remotes/origin/main',NEW,OLD],cwd=R,env=env,check=True)
else:assert origin==NEW
adopted={}
for name in ['docs/HANDOFF.md','tests/unit/deploy/test_wrappers_static.py']:
    p=root/name;before=current_safe[name];state=preserved['safe_named_files'][name]
    if before is None:adopted[name]='PREEXISTING_DELETION_INTENT_PRESERVED';continue
    expected_before=Path(state['backup']).read_bytes()
    if before==known[name]:adopted[name]='ALREADY_KNOWN_MERGED_BYTES';continue
    if state['state']=='CLEAN' and before==expected_before:
        assert p.read_bytes()==before;p.write_bytes(known[name]);adopted[name]='KNOWN_MERGED_BYTES_INSTALLED'
    else:
        extra=recovery/'concurrent-known-source'/name;extra.parent.mkdir(parents=True,exist_ok=True);extra.write_bytes(before);adopted[name]='WORKING_WIP_PRESERVED_NOT_OVERWRITTEN'
name='deploy/router/bootstrap.example.toml';p=root/name
if preserved['opaque_example']['state']=='PREEXISTING_ABSENT_DELETION_INTENT':
    adopted[name]='ORIGINAL_DELETION_INTENT_PRESERVED'
else:
    # Preserve any concurrent new leaf opaquely too; never stat/open/hash unknown bytes.
    parent=(recovery/'opaque-after-merge/deploy/router');parent.mkdir(parents=True);assert parent.resolve(strict=True).is_relative_to(root/'.git');sourceparent=p.parent.resolve(strict=True);assert sourceparent==root/'deploy/router'
    try:os.rename(str(p),str(parent/'bootstrap.example.toml'));concurrent='OPAQUE_CONCURRENT_LEAF_PRESERVED'
    except FileNotFoundError:concurrent='NO_CONCURRENT_LEAF_RENAME_OUTCOME'
    with p.open('xb') as f:f.write(known[name])
    adopted[name]={'state':'KNOWN_FRESH_PUBLIC_TEMPLATE_INSTALLED','concurrent':concurrent,'sha256':sha(known[name]),'bytes':len(known[name])}
assert git('rev-parse','HEAD').decode().strip()==NEW and indexrows()==new
assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==NEW
result={'at':datetime.now(timezone.utc).isoformat(),'status':'CANONICAL_MAIN_FAST_FORWARD_METADATA_ADOPTED_VERIFIED_MERGE203','main':NEW,'tree':TREE,'index_all2487_matches_merged_tree':True,'actual_private_bootstrap_toml':'COMPLETELY_UNTOUCHED_NO_STAT_BODY_HASH_RENAME','opaque_original_recovery':preserved['opaque_example'],'named_files':adopted,'all_other_working_bytes':'UNTOUCHED_NOT_GLOBALLY_READ_OR_CLEAN_CLAIMED','no_generic_status_pull_reset':True,'next':'record actualMERGED in existingHANDOFF/sharedmemory using ordinary docs commit, normalSync now safe forfreshpublictree, then release206lease','phase5_phase6':'OPEN'}
out=D/'CANONICAL_ADOPTION.json';assert not out.exists();out.write_bytes(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));print(json.dumps(result),flush=True);print('RECEIPT',sha(out.read_bytes()),flush=True)
