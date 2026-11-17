from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=TA/'pr206-verified-merge-20261117-v1';H=lambda b:hashlib.sha256(b).hexdigest();env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');BASE='26e25763635393fbf231bfbbd94b194acb3bc5be';M='4714d494a5c7b078596491bf00c19d891fd73773';TREE='479a9d0a45ccffb8132102e6c9532b30d85a389c';PROTECTED=b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env)
def save(p,j):
    with p.open('xb')as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return H(p.read_bytes())
raw=(D/'RESULT.json').read_bytes();assert H(raw)=='7a7eea4e43b6c07c7ce2ae48a8bab8227b90b466200c4081eb5d125ee909cfa9';merged=json.loads(raw);assert merged['merge_commit']==M and merged['merge_tree']==TREE and merged['parents']==[BASE,'c599c4a18389a00eb36039528899f2b0c5c16e84']
assert git('symbolic-ref','HEAD').decode().strip()=='refs/heads/main';head=git('rev-parse','HEAD').decode().strip();origin=git('rev-parse','refs/remotes/origin/main').decode().strip();assert head in(BASE,M)and origin in(BASE,M)
def tree(ref):
    out={}
    for e in git('ls-tree','-r','-z',ref).split(b'\0'):
        if not e:continue
        f,n=e.split(b'\t',1);mode,kind,oid=f.split();assert oid!=PROTECTED and n!=b'deploy/router/bootstrap.toml';out[n.decode('utf-8')]=(mode.decode(),oid.decode())
    assert len(out)==2487;return out
old=tree(BASE);new=tree(M);current=tree(head);index={}
for e in git('ls-files','-s','-z').split(b'\0'):
    if not e:continue
    f,n=e.split(b'\t',1);mode,oid,stage=f.split();assert stage==b'0'and oid!=PROTECTED and n!=b'deploy/router/bootstrap.toml';index[n.decode('utf-8')]=(mode.decode(),oid.decode())
assert index==current and len(index)==2487
allowed=['docs/HANDOFF.md','docs/spec/readme-answers.md','scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py'];changed=sorted(n for n in old if old[n]!=new[n]);assert changed==sorted(['docs/HANDOFF.md','scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py'])
assert set(old)==set(new)==set(index)and git('ls-remote','origin','refs/heads/main').decode().split()[0]==M
before={};fresh={}
for n in allowed:
    p=R/n;b=p.read_bytes();known=git('cat-file','blob',head+':'+n);assert b==known,'local WIP in allowedpublicpath: '+n
    before[n]={'sha256':H(b),'bytes':len(b),'index_oid':index[n][1]};fresh[n]=git('cat-file','blob',M+':'+n)
    assert git('hash-object','--stdin',input=b'')if False else True
backup=D/'canonical-public-before';backup.mkdir(exist_ok=False)
for n in changed:
    p=backup/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((R/n).read_bytes());assert H(p.read_bytes())==before[n]['sha256']
save(D/'CANONICAL_BEFORE.json',{'at':datetime.now(timezone.utc).isoformat(),'head':head,'origin_main':origin,'index_count':len(index),'index_matches_HEAD':True,'global_protected_aliases':[],'changed_public_paths':changed,'bounded_public5':before,'all_other_working_paths':'UNEXAMINED_UNTOUCHED','no_private_body_stat_hash_or_untracked_discovery':True})
if head==BASE:
    commands=['start',f'update refs/heads/main {M} {BASE}']
    if origin==BASE:commands.append(f'update refs/remotes/origin/main {M} {BASE}')
    else:commands.append(f'verify refs/remotes/origin/main {M}')
    commands.extend(['prepare','commit']);subprocess.run(['git','-c','core.fsmonitor=false','update-ref','--stdin'],input=('\n'.join(commands)+'\n').encode('utf-8'),cwd=R,env=env,check=True,stdout=subprocess.PIPE)
    save(D/'CANONICAL_REFS_MOVED.json',{'main':M,'origin_main':M,'ff_from':BASE,'working_files_pending':changed})
    subprocess.run(['git','-c','core.fsmonitor=false','read-tree',M],cwd=R,env=env,check=True)
    for n in changed:
        assert H((R/n).read_bytes())==before[n]['sha256'];(R/n).write_bytes(fresh[n])
elif origin==BASE:subprocess.run(['git','-c','core.fsmonitor=false','update-ref','refs/remotes/origin/main',M,BASE],cwd=R,env=env,check=True)
assert git('rev-parse','HEAD').decode().strip()==M and git('rev-parse','refs/heads/main').decode().strip()==M and git('rev-parse','refs/remotes/origin/main').decode().strip()==M
after={}
for n in allowed:
    b=(R/n).read_bytes();assert b==fresh[n];after[n]={'sha256':H(b),'bytes':len(b)}
post={}
for e in git('ls-files','-s','-z').split(b'\0'):
    if not e:continue
    f,n=e.split(b'\t',1);mode,oid,stage=f.split();assert stage==b'0'and oid!=PROTECTED and n!=b'deploy/router/bootstrap.toml';post[n.decode('utf-8')]=(mode.decode(),oid.decode())
assert post==new and git('rev-parse','HEAD^{tree}').decode().strip()==TREE
result={'at':datetime.now(timezone.utc).isoformat(),'status':'CANONICAL_MAIN_INDEX_AND_BOUNDED_PUBLIC_FILES_ADOPTED_VERIFIED','PR':206,'merge_commit':M,'tree':TREE,'main':M,'origin_main':M,'index_count':2487,'index_exact_merge_tree':True,'changed_public4_installed':changed,'bounded_public5_after':after,'preservation':'Beforebytesofchangedpublic4savedincanonical-public-before; fileswerecleanvsHEAD; otherWIPunexamined/untouched','protected':'Actualprivatebootstrap/old007735aliases/opaqueRecovery neverbody/stat/hash/materialized; no normalgitstatus/untrackeddiscovery/sync','merge_receipt_sha256':'7a7eea4e43b6c07c7ce2ae48a8bab8227b90b466200c4081eb5d125ee909cfa9','fullphase5_phase6':'OPEN','canonical_HF_actual_MERGED_update':'PENDINGownerboundedDoccommit afterthisactualadoptionproof','normal_sync':'NOT_RUN_UNSAFE_REGISTERED_LEGACY_WORKTREE207UNMERGED'};rh=save(D/'CANONICAL_ADOPTION.json',result)
with(TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8')as f:f.write(json.dumps({'at':result['at'],'action':'adoptVerified206CanonicalMainIndexPublic4PreservePublicWIP','merge':M,'receipt':rh,'phase5_phase6':'OPEN'})+'\n')
print(json.dumps({'main':M,'tree':TREE,'receipt':str(D/'CANONICAL_ADOPTION.json'),'sha256':rh,'changed_public_paths':changed}),flush=True)
