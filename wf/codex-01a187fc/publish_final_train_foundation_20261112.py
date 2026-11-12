from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); F=R/'.claude/worktrees/p56-final-integration'; E=R/'.cache/p6-full-closure/final-train-foundation-20261112'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'); GH='C:/Program Files/GitHub CLI/gh.exe'
def call(argv,cwd=F):
    return subprocess.check_output(argv,cwd=cwd,env=env,text=True,encoding='utf-8').strip()
def git(*args): return call(['git','-c','core.fsmonitor=false',*args])
foundation=json.loads((E/'FOUNDATION.json').read_bytes()); before=foundation['head']
assert git('rev-parse','HEAD')==before and not git('status','--porcelain')
body='''The final Phase 5/6 carrier needs the governed deployment selector and bounded lock wait, early secret-name snapshot filtering, and the original-session worker cleanup controls together. This draft integrates PR170, PR171 and PR172 with ordinary merge commits. The five non-document files remain byte-identical to their exact supplier heads; documentation conflicts preserve current main state and the supplier lessons.

Supplier heads:
- #170: 3a8771be7fa963469f81c6db77ff1698cd00fc8e
- #171: 2e7f96937bb7b7a531101912c71a582917eceb63 (only HANDOFF differs from qualified f40793de6c6c00f651ea9d349cb62be04cc7942d)
- #172: d1b51a108fbb8ebe8db69961a63ce69531cfe8a0

Validation: original supplier reviews and pre-gates are closed. Their local affected runs passed 1,914; 1,923 plus one approved SI5 skip; and 10 tests. Original bounded ARM diagnostics passed 20, 7 and 10 respectively and remain diagnostic-only evidence. No test or gate was rerun for this preparation, and the combined candidate is not qualified yet.

Root still owns current composition checks, remaining product/dependency integration, the one complete final train gate/review, exact-head merges and release. Ongoing quality, AnyIO, S9, native PRIMARY receiver and RouteB work is excluded. This draft grants no main merge, router action or phase acceptance.

Exact source, input-delta and receipt manifest: .cache/p6-full-closure/final-train-foundation-20261112/FOUNDATION.json (mirrored through sync-state when the normal synchronizer obtains its lock).
'''
body_path=E/'PR_BODY.txt'; assert not body_path.exists();body_path.write_text(body,encoding='utf-8')
existing=json.loads(call([GH,'pr','list','--repo','prositesa/crypto','--state','open','--head',foundation['branch'],'--json','number,url,headRefOid']))
assert existing==[]
url=call([GH,'pr','create','--repo','prositesa/crypto','--base','main','--head',foundation['branch'],'--draft','--title','Prepare Phase 5/6 tool foundation from PR170–172','--body-file',str(body_path)])
pr=json.loads(call([GH,'pr','view',url,'--repo','prositesa/crypto','--json','number,url,headRefOid,state,isDraft']))
assert pr['headRefOid']==before and pr['state']=='OPEN' and pr['isDraft'] is True
p=F/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8')
note=f'\n- **Final-train foundation draft PR{pr["number"]}:** {url}. Source-only assembly from exact PR170/171/172 is pushed. Its combined checks/review/final-train acceptance remain OPEN; no auto-merge or main mutation. FOUNDATION.json binds the source assembly; PR_HANDOFF.json binds this docs-only delivery head and unchanged source blobs. Root owns continuation and canonical work-board update.\n\n'
i=old.index('\n',old.index('## Now'))+1; new=old[:i]+note+old[i:]
new=new.replace('| P5/6 final-train tool foundation | Root/final_train_prepare / win-naji | PREPARED source-only',f'| P5/6 final-train tool foundation | Root/final_train_prepare / win-naji; PR{pr["number"]} DRAFT | PREPARED source-only')
assert p.read_text(encoding='utf-8')==old;p.write_text(new,encoding='utf-8')
git('add','docs/HANDOFF.md');git('commit','-m',f'docs: hand foundation PR{pr["number"]} to Root for final integration')
head=git('rev-parse','HEAD'); assert git('diff','--name-only',before,head)=='docs/HANDOFF.md'
for name,entry in foundation['source_files'].items():
    assert git('rev-parse',head+':'+name)==entry['git']['oid']
    assert hashlib.sha256((F/name).read_bytes()).hexdigest()==entry['sha256']
git('push','origin',foundation['branch'])
pr=json.loads(call([GH,'pr','view',url,'--repo','prositesa/crypto','--json','number,url,headRefOid,state,isDraft']))
assert pr['headRefOid']==head and pr['isDraft'] is True and pr['state']=='OPEN'
data={'status':'DRAFT_DELIVERED_SOURCE_ONLY_UNQUALIFIED_COMPOSITION','head':head,'tree':git('rev-parse','HEAD^{tree}'),'pr':pr,'foundation_head':before,'foundation_sha256':hashlib.sha256((E/'FOUNDATION.json').read_bytes()).hexdigest(),'delta_from_foundation':['docs/HANDOFF.md'],'all_five_source_blobs_and_physical_hashes_held':True,'worktree_clean':not git('status','--porcelain'),'qualification':'Root current composition checks and final complete train required','sync':'Startup sync/status LOCK_HELD; branch and PR pushed/verified, ignored evidence mirror not confirmed','created_utc':datetime.now(timezone.utc).isoformat()}
(E/'PR_HANDOFF.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(json.dumps(data));print('PR_HANDOFF_SHA256',hashlib.sha256((E/'PR_HANDOFF.json').read_bytes()).hexdigest())
