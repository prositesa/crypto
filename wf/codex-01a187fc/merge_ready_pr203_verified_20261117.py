from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess,time
R=Path('C:/Users/NSDAA/CRYPTO');TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1';D=TA/'pr203-verified-merge-20261117-v1';D.mkdir(exist_ok=False)
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');GH='C:/Program Files/GitHub CLI/gh.exe';sha=lambda b:hashlib.sha256(b).hexdigest();BASE='534302c05573c085b86f78b4ba46bd2aa327ba3b';HEAD='4f7cf8766f387370ef116a0decd49ab2baabbcd8';TREE='7c00013692b7c00adfcf2ff257a89d318a992f7d'
def run(argv):return subprocess.check_output(argv,cwd=R,env=env)
def git(*a):return run(['git','-c','core.fsmonitor=false',*a])
def save(name,j):
    p=D/name
    with p.open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return sha(p.read_bytes())
ready=(B/'safe-public-bootstrap-template-v1/task-ready-packet-v1/READY.json').read_bytes();assert sha(ready)=='503ddc95bc9492df5a47c5efd17e9435695eb2c13b9189ad56c3ff9d8dcd7ca4';q=json.loads(ready);assert q['expected_PR_head']==HEAD and q['expected_tree']==TREE and q['publication_holds_released']
preserve=(TA/'PR203_CANONICAL_PREMERGE_PRESERVATION_20261117.json').read_bytes();assert sha(preserve)=='8ce8876883afcf671b56b54a2b04cbbd9d7ca799b8c6c557ff2f5fc57735bf57'
for p,h in [(B/'safe-public-bootstrap-template-v1/pg4-fast-prep/actual-pg/RESULT.json','b057e946e337526ec9e2956e14cbc68cd054321a59055e590905955431e88bda'),(B/'safe-public-bootstrap-template-v1/pg4-fast-prep/actual-pg/terminal-audit-v1/RESULT.json','c2b5e99702959023fe76fe757dc91c55dbb44e4c4103a4ea13781060a6f4f938'),(B/'safe-public-bootstrap-template-v1/pg3-prep/actual-pg/terminal-audit-v1/RESULT.json','9d33346868538dc5749c1d6ca10c5f281a75f8d7d4de13e885eda415b705551d')]:assert sha(p.read_bytes())==h
entries={}
for record in git('ls-tree','-r','-z',HEAD).split(b'\0'):
    if not record:continue
    f,n=record.split(b'\t',1);mode,kind,oid=f.decode().split();n=n.decode('utf-8');assert kind=='blob' and mode in ('100644','100755');assert '\\' not in n and all(x not in ('','.','..') for x in n.split('/'));assert oid!='007735c8c2f6a76bc7e5788597dbf8b32228b47f';entries[n]={'mode':mode,'oid':oid}
assert len(entries)==2487 and 'deploy/router/bootstrap.toml' not in entries and git('rev-parse',HEAD+'^{tree}').decode().strip()==TREE
save('SOURCE_METADATA.json',{'HEAD':HEAD,'tree':TREE,'entries':entries,'no_protected_oid_or_actual_private_name':True})
actualmain=git('ls-remote','origin','refs/heads/main').decode().split()[0];assert actualmain==BASE
before=json.loads(run([GH,'pr','view','203','--repo','prositesa/crypto','--json','number,state,isDraft,headRefOid,baseRefOid,mergeable,mergeStateStatus']).decode('utf-8'));assert before['state']=='OPEN' and before['headRefOid']==HEAD and before['mergeable']=='MERGEABLE' and before['mergeStateStatus'] in ('CLEAN','BLOCKED')
save('BEFORE_GITHUB.json',before)
save('START.json',{'at':datetime.now(timezone.utc).isoformat(),'action':'VERIFIED_ORDINARY_MERGE_203','expected_head':HEAD,'expected_tree':TREE,'expected_base_actual_lsremote':BASE,'ready_packet_sha256':sha(ready),'canonical_preservation_sha256':sha(preserve),'phase5_phase6':'OPEN'})
if before['isDraft']:
    subprocess.run([GH,'pr','ready','203','--repo','prositesa/crypto'],cwd=R,env=env,check=True)
again=json.loads(run([GH,'pr','view','203','--repo','prositesa/crypto','--json','state,isDraft,headRefOid']).decode('utf-8'));assert again['state']=='OPEN' and not again['isDraft'] and again['headRefOid']==HEAD
assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==BASE
subprocess.run([GH,'pr','merge','203','--repo','prositesa/crypto','--merge','--match-head-commit',HEAD],cwd=R,env=env,check=True)
after=None
for attempt in range(4):
    after=json.loads(run([GH,'pr','view','203','--repo','prositesa/crypto','--json','state,headRefOid,mergeCommit,mergedAt,url']).decode('utf-8'))
    if after['state']=='MERGED' and after['mergeCommit']:break
    time.sleep(1)
assert after and after['state']=='MERGED' and after['headRefOid']==HEAD and after['mergedAt'] and after['mergeCommit']
merged=after['mergeCommit']['oid'];commit=json.loads(run([GH,'api',f'repos/prositesa/crypto/git/commits/{merged}']).decode('utf-8'));assert commit['tree']['sha']==TREE and [p['sha'] for p in commit['parents']]==[BASE,HEAD]
assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==merged
save('AFTER_GITHUB.json',after);save('MERGE_COMMIT_METADATA.json',commit)
rh=save('RESULT.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'VERIFIED_MERGED_GITHUB_ORDINARY_TWO_PARENT_EXACT_HEAD_TREE','PR':203,'expected_head':HEAD,'expected_base':BASE,'merge_commit':merged,'tree':TREE,'parents':[BASE,HEAD],'PR_url':after['url'],'source_acceptance':'actual0a hostfullgate+PG4/sourceIR/currentdocbridge retained by ready503d, allsource/test/locks/architecture held','canonical_adoption':'PENDING metadata-only after protectedopaqueleaf preservation8ce887; no genericpull/reset/status','router_deploy':False,'phase5_phase6':'OPEN'})
print(json.dumps({'status':'VERIFIED_MERGED','PR':203,'merge_commit':merged,'tree':TREE,'result_sha256':rh,'canonical_adoption':'PENDING'}),flush=True)
