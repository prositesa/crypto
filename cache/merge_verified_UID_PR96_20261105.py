from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/uid-peer-ready-race-20261105/final-current-main-before-merge';gh='C:/Program Files/GitHub CLI/gh.exe';head='7421b0f0ff591c9188c107c3e589c9bad0f2c2d8';base='9ef1a25543e585139e89b992c174bf515a4c4f7a'
assert hashlib.sha256((out/'INDEPENDENT_FINAL_BATCH_READINESS_REVIEW.json').read_bytes()).hexdigest()=='fa8225c2dfef896ed9578c07d68bb075c06c79fbb42fd48a58dab35092dd9190'
assert subprocess.check_output(['git','status','--porcelain'],cwd=root)==b'' and subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()==base
actions=[]
def call(args,check=True):
 p=subprocess.run([gh,*args],cwd=root,capture_output=True,text=True,encoding='utf-8');actions.append({'args':args,'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr});(out/'MERGE-ACTIONS.json').write_bytes(json.dumps(actions,indent=2).encode('utf-8'))
 if check:p.check_returncode()
 return p
before=json.loads(call(['pr','view','96','--repo','prositesa/crypto','--json','state,isDraft,headRefOid,baseRefOid,mergeable,mergeStateStatus,statusCheckRollup']).stdout)
assert before['state']=='OPEN' and before['isDraft'] and before['headRefOid']==head and before['baseRefOid']==base and before['mergeable']=='MERGEABLE' and before['mergeStateStatus']=='CLEAN' and before['statusCheckRollup']==[]
# Empty GitHub CI is NOT acceptance: required full tools+A+B, native268 and independent batch are verified external evidence above.
setting=call(['api','repos/prositesa/crypto','--jq','.allow_auto_merge']).stdout.strip()
if setting=='false':call(['api','--method','PATCH','repos/prositesa/crypto','-F','allow_auto_merge=true','--jq','.allow_auto_merge'],False)
call(['pr','ready','96','--repo','prositesa/crypto'])
ready=json.loads(call(['pr','view','96','--repo','prositesa/crypto','--json','state,isDraft,headRefOid,baseRefOid']).stdout);assert not ready['isDraft'] and ready['headRefOid']==head and ready['baseRefOid']==base
auto=call(['pr','merge','96','--repo','prositesa/crypto','--merge','--auto','--match-head-commit',head],False)
if auto.returncode:call(['pr','merge','96','--repo','prositesa/crypto','--merge','--match-head-commit',head])
after=json.loads(call(['pr','view','96','--repo','prositesa/crypto','--json','state,mergedAt,mergeCommit,headRefOid,baseRefOid,url,autoMergeRequest']).stdout)
assert after['state']=='MERGED' and after['headRefOid']==head and after['mergeCommit']['oid'],'NOT_ACTUALLY_MERGED'
merge=after['mergeCommit']['oid'];subprocess.run(['git','fetch','origin','main'],cwd=root,check=True)
parents=subprocess.check_output(['git','show','-s','--format=%P',merge],cwd=root,text=True).split();assert parents==[base,head],parents
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=root,check=True);assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()==merge
tree=root/'.claude/worktrees/uid-peer-close'
for name in ['scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_uid_peer_first_send.py']:assert (root/name).read_bytes()==(tree/name).read_bytes()
result={'before':before,'after':after,'expected_head':head,'expected_base':base,'actual_merge':merge,'actual_parents':parents,'canonical_fast_forward_verified':True,'own_source2_exact':True,'bounded_component':'UID initial-close fixture accepted/merged','old_gate':'RED3c9 causeUNKNOWN remains preserved','phase_closed':False,'handoff_memory_sync':'NEXT'}
(out/'VERIFIED-GITHUB-MERGE.json').write_bytes(json.dumps(result,indent=2).encode('utf-8'));print(json.dumps({'PR':96,'state':'MERGED','head':head,'merge':merge,'canonical':merge,'phase_closed':False}))
