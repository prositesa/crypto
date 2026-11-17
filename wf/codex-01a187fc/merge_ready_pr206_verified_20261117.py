from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-formal7-preparation-v1/formal-v2/current26e-preparation-v1';GH='C:/Program Files/GitHub CLI/gh.exe';H=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p)if str(p).startswith('\\\\?\\')else'\\\\?\\'+str(p));env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');HEAD='c599c4a18389a00eb36039528899f2b0c5c16e84';BASE='26e25763635393fbf231bfbbd94b194acb3bc5be';TREE='479a9d0a45ccffb8132102e6c9532b30d85a389c'
def run(*args):return subprocess.check_output(list(args),cwd=R,env=env)
def git(*args):return run('git','-c','core.fsmonitor=false',*args)
def gh(*args):return run(GH,*args)
def checked(p,h):
    b=xp(p).read_bytes();assert H(b)==h,str(p);return json.loads(b)
def save(p,j):
    with p.open('xb')as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return H(p.read_bytes())
ready=checked(D/'READY.json','232e75c43287c6a31ae649d0b00f16333e7782cf2073f765e40acf52a4da01fd');admission=checked(D/'root-final-component-admission-v1/RESULT.json','3b5da5fd28761e1442c9df55970d72d52eecaab379e34a21abca14784dfdd1a0');bridge=checked(D/'final-hf-bridge-v1/RESULT.json','3ac6ba07180189d61951eae82097f36b9350ca0e566315e92b6ec612b8ea102f');evidence=checked(D/'COMPONENT_EVIDENCE.json','71f1523fa959cae6d573cb2db16bf6d367781423bfcac8cad923aa77ba0dfbfa');checked(D/'root-ready-head-review-v1/RESULT.json','21964c2363eaad6fbf37f71151cc10ce861db5dc0f0b98fe8ff2b070f9296681');preflight=checked(TA/'pr206-canonical-adoption-preflight-20261117-v1/INDEPENDENT_CANONICAL_PREFLIGHT.json','d6e9a816177a341af7e0eb4b500f110e0603a53550653904044fa32af32201b9')
assert ready['expected_head']==HEAD and ready['expected_tree']==TREE and ready['current_main']==BASE and ready['status']=='READY_FOR_ROOT_P5_VERIFIED_ORDINARY_MERGE'
assert ready['source_review_closed']and ready['current_default_pg_and_after_qualified']and ready['owned_test_processes_terminal']and ready['native_cleanup_and_OOM_proof_complete']
assert admission['status']=='COMPONENT_ACCEPTED_READY_FOR_FINAL_HEAD_BRIDGE'and admission['leg_results']=={'x86A':[1982,1],'nativeA':[1983,0],'x86B':[1982,1],'nativeB':[1983,0]}
assert bridge['final_head']==HEAD and bridge['final_tree']==TREE and bridge['changed_vs_frozen']==['docs/HANDOFF.md']
seen={}
def verify_refs(v):
    if isinstance(v,dict):
        p=v.get('path');h=v.get('sha256')
        if isinstance(p,str)and isinstance(h,str)and p.lower().endswith('.json')and(p.startswith('C:')or p.startswith('\\\\?\\C:')):
            assert '/.git/local-opaque-recovery/'not in p.replace('\\','/')and'bootstrap.toml'not in p
            checked(p,h);seen[p]=h
        for x in v.values():verify_refs(x)
    elif isinstance(v,list):
        for x in v:verify_refs(x)
verify_refs(evidence)
def tree_rows(ref):
    rows={}
    for e in git('ls-tree','-r','-z',ref).split(b'\0'):
        if not e:continue
        f,n=e.split(b'\t',1);mode,kind,oid=f.split();name=n.decode('utf-8');assert oid!=b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'and name!='deploy/router/bootstrap.toml';rows[name]=(mode.decode(),kind.decode(),oid.decode())
    assert len(rows)==2487;return rows
final=tree_rows(HEAD);frozen=tree_rows(ready['frozen_source']['head']);base=tree_rows(BASE);assert set(final)==set(frozen)==set(base)
assert [n for n in final if final[n]!=frozen[n]]==['docs/HANDOFF.md']
assert sorted(n for n in final if final[n]!=base[n])==sorted(ready['effective_changed_paths'])
assert git('rev-parse',HEAD+'^{tree}').decode().strip()==TREE
for n,h in ready['source3_sha256'].items():assert H(git('cat-file','blob',HEAD+':'+n))==h
observation=json.loads(gh('pr','view','206','--repo','prositesa/crypto','--json','state,isDraft,headRefOid,baseRefName,mergeable'))
assert observation['state']=='OPEN'and observation['headRefOid']==HEAD and observation['baseRefName']=='main'and observation['mergeable']=='MERGEABLE'
assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==BASE
out=TA/'pr206-verified-merge-20261117-v1';out.mkdir(exist_ok=False);at=datetime.now(timezone.utc).isoformat()
save(out/'BEFORE.json',{'at':at,'expected_head':HEAD,'expected_tree':TREE,'base':BASE,'actual_github':observation,'independent_refs_verified':seen,'source3_sha256':ready['source3_sha256'],'canonical_preflight':'d6e9a816177a341af7e0eb4b500f110e0603a53550653904044fa32af32201b9','protected':'No NAME/OID aliases before any Git body read; private realbootstrap andopaqueRecovery untouched'})
repo=json.loads(gh('api','repos/prositesa/crypto'));setting={'before':repo.get('allow_auto_merge'),'requested_by_user':True}
if not setting['before']:
    p=subprocess.run([GH,'api','--method','PATCH','repos/prositesa/crypto','-F','allow_auto_merge=true'],cwd=R,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    setting['exit']=p.returncode
    if p.returncode==0:setting['after']=json.loads(p.stdout).get('allow_auto_merge')
    else:setting['unavailable_error']=p.stderr.decode('utf-8',errors='replace')[-1800:]
else:setting['after']=True
save(out/'AUTO_MERGE_SETTING.json',setting)
gh('pr','ready','206','--repo','prositesa/crypto')
pre=json.loads(gh('pr','view','206','--repo','prositesa/crypto','--json','state,isDraft,headRefOid'));assert pre['state']=='OPEN'and not pre['isDraft']and pre['headRefOid']==HEAD
assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==BASE
merge_output=gh('pr','merge','206','--repo','prositesa/crypto','--merge','--match-head-commit',HEAD).decode('utf-8')
actual=json.loads(gh('api','repos/prositesa/crypto/pulls/206'));assert actual['merged']and actual['state']=='closed'and actual['head']['sha']==HEAD;merged=actual['merge_commit_sha']
commit=json.loads(gh('api','repos/prositesa/crypto/git/commits/'+merged));parents=[v['sha']for v in commit['parents']];assert parents==[BASE,HEAD]and commit['tree']['sha']==TREE
assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==merged
subprocess.run(['git','-c','core.fsmonitor=false','fetch','--no-tags','origin',merged],cwd=R,env=env,check=True)
assert git('rev-parse',merged+'^{tree}').decode().strip()==TREE and git('rev-list','--parents','-n','1',merged).decode().split()==[merged,BASE,HEAD]
result={'at':datetime.now(timezone.utc).isoformat(),'status':'VERIFIED_MERGED_CANONICAL_ADOPTION_PENDING','PR':206,'url':'https://github.com/prositesa/crypto/pull/206','expected_head':HEAD,'merge_commit':merged,'merge_tree':TREE,'parents':parents,'github_merged_at':actual['merged_at'],'ordinary_two_parent_merge_verified':True,'actual_remote_main':merged,'ready_packet_sha256':'232e75c43287c6a31ae649d0b00f16333e7782cf2073f765e40acf52a4da01fd','component_admission':'3b5da5fd28761e1442c9df55970d72d52eecaab379e34a21abca14784dfdd1a0','independent_json_refs_reverified':len(seen),'repo_auto_merge_setting':setting,'canonical_adoption':'PENDINGcheckedpublic4pathinstall/indexffwithpreservation','global_sync':'NOT_RUN_UNSAFE_REGISTERED_LEGACY_WORKTREES_207UNMERGED','phase5_phase6':'OPEN'};rh=save(out/'RESULT.json',result)
with(TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8')as f:f.write(json.dumps({'at':result['at'],'action':'markready_merge206_verifiedExactHeadParentsTreeRemote','merge':merged,'receipt':rh,'phase5_phase6':'OPEN'})+'\n')
print(json.dumps({'merge_commit':merged,'tree':TREE,'parents':parents,'receipt':str(out/'RESULT.json'),'sha256':rh,'repo_auto_merge_setting':setting}),flush=True)
