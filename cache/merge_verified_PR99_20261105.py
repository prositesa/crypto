from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p5-financial-load-diagnostic1/validation-remedy-candidate/final-after-UID-merge-20261105';gh='C:/Program Files/GitHub CLI/gh.exe';head='5c22b1f02538622287d45e6fad84b0c80fedda9f';base='c6320545a8349f866359fa9ef14ee8ead1f16cea'
assert hashlib.sha256((out/'INDEPENDENT_FINAL_BATCH_READINESS_REVIEW.json').read_bytes()).hexdigest()=='b40e086805587d7daf03c0077a2154dc73f72c05fc1c72e74d56524b6bd221d4'
assert subprocess.check_output(['git','status','--porcelain'],cwd=root)==b'' and subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()==base
actions=[]
def call(args,check=True):
 p=subprocess.run([gh,*args],cwd=root,capture_output=True,text=True,encoding='utf-8');actions.append({'args':args,'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr});(out/'MERGE-ACTIONS.json').write_bytes(json.dumps(actions,indent=2).encode('utf-8'))
 if check:p.check_returncode()
 return p
before=json.loads(call(['pr','view','99','--repo','prositesa/crypto','--json','state,isDraft,headRefOid,baseRefOid,mergeable,mergeStateStatus,statusCheckRollup']).stdout)
assert before['state']=='OPEN' and before['isDraft'] and before['headRefOid']==head and before['baseRefOid']==base and before['mergeable']=='MERGEABLE' and before['mergeStateStatus']=='CLEAN' and before['statusCheckRollup']==[]
# Required acceptance is actual external full tools+A+B+native scope+independent batch, not the empty GitHub CI list.
call(['pr','ready','99','--repo','prositesa/crypto']);ready=json.loads(call(['pr','view','99','--repo','prositesa/crypto','--json','state,isDraft,headRefOid,baseRefOid']).stdout);assert not ready['isDraft'] and ready['headRefOid']==head and ready['baseRefOid']==base
auto=call(['pr','merge','99','--repo','prositesa/crypto','--merge','--auto','--match-head-commit',head],False)
if auto.returncode:call(['pr','merge','99','--repo','prositesa/crypto','--merge','--match-head-commit',head])
after=json.loads(call(['pr','view','99','--repo','prositesa/crypto','--json','state,mergedAt,mergeCommit,headRefOid,baseRefOid,url,autoMergeRequest']).stdout);assert after['state']=='MERGED' and after['headRefOid']==head and after['mergeCommit']['oid'],'NOT_ACTUALLY_MERGED'
merge=after['mergeCommit']['oid'];subprocess.run(['git','fetch','origin','main'],cwd=root,check=True);parents=subprocess.check_output(['git','show','-s','--format=%P',merge],cwd=root,text=True).split();assert parents==[base,head],parents
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=root,check=True);assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()==merge
tree=root/'.claude/worktrees/fresh-replay-validation';own=['src/trader/risk/cash.py','src/trader/risk/reservations.py','src/trader/risk/durable_state.py','src/trader_domain/risk_replay.py','tests/unit/risk/test_fresh_replay_derivation.py']
for n in own:assert (root/n).read_bytes()==(tree/n).read_bytes()
result={'before':before,'after':after,'expected_head':head,'expected_base':base,'actual_merge':merge,'actual_parents':parents,'canonical_fast_forward_verified':True,'own_source5_exact':True,'bounded_component':'pure owned-call financial replay producer accepted/merged','dependent_scope':'Snapshot100/financial91/actualruntime/phaseOPEN','phase_closed':False,'handoff_memory_sync':'NEXT'}
(out/'VERIFIED-GITHUB-MERGE.json').write_bytes(json.dumps(result,indent=2).encode('utf-8'));print(json.dumps({'PR':99,'state':'MERGED','head':head,'merge':merge,'canonical':merge,'phase_closed':False}))
