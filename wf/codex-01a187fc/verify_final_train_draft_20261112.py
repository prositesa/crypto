from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); F=R/'.claude/worktrees/p56-final-integration'; E=R/'.cache/p6-full-closure/final-train-foundation-20261112'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'); GH='C:/Program Files/GitHub CLI/gh.exe'
def call(argv): return subprocess.check_output(argv,cwd=F,env=env,text=True,encoding='utf-8').strip()
def git(*args): return call(['git','-c','core.fsmonitor=false',*args])
foundation=json.loads((E/'FOUNDATION.json').read_bytes());head=git('rev-parse','HEAD')
assert head=='ea90c971733ac2ef1bbdb072aabb7d82b180c3c4'
assert git('diff','--name-only',foundation['head'],head)=='docs/HANDOFF.md'
assert not git('status','--porcelain')
assert git('ls-remote','origin','refs/heads/'+foundation['branch']).split()[0]==head
pr=json.loads(call([GH,'pr','view','173','--repo','prositesa/crypto','--json','number,url,headRefOid,state,isDraft']))
assert pr['headRefOid']==head and pr['isDraft'] is True and pr['state']=='OPEN'
for name,value in foundation['source_files'].items():
    assert git('rev-parse',head+':'+name)==value['git']['oid']
    assert hashlib.sha256((F/name).read_bytes()).hexdigest()==value['sha256']
data={'status':'DRAFT_DELIVERED_SOURCE_ONLY_UNQUALIFIED_COMPOSITION','head':head,'tree':git('rev-parse','HEAD^{tree}'),'pr':pr,'foundation_head':foundation['head'],'foundation_sha256':hashlib.sha256((E/'FOUNDATION.json').read_bytes()).hexdigest(),'delta_from_foundation':['docs/HANDOFF.md'],'all_five_source_blobs_and_physical_hashes_held':True,'worktree_clean':True,'qualification':'Root current composition checks and final complete train required','publication_guard':'Immediate after-push PR snapshot failed exact publication assertion; no acceptance packet emitted. Subsequent original branch ref and PR API both match exact current head; no second mutation or PR creation.','sync':'Startup sync/status LOCK_HELD; branch and draft PR pushed/verified, final normal sync pending; ignored evidence mirror not confirmed','created_utc':datetime.now(timezone.utc).isoformat()}
p=E/'PR_HANDOFF.json'; assert not p.exists();p.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(json.dumps(data));print('PR_HANDOFF_SHA256',hashlib.sha256(p.read_bytes()).hexdigest())
