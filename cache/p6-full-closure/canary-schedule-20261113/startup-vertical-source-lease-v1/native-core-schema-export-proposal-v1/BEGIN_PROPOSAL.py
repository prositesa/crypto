from pathlib import Path
from datetime import datetime, timezone
import hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO')
E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1'
claimraw=(E/'root-before-cache-edit-claim-v1/CLAIM.json').read_bytes()
assert hashlib.sha256(claimraw).hexdigest()=='cc5f5e49e6a1af0345c4977b8170d41a5d2e341068f11f2e7ea62da8d89eb299'
claim=json.loads(claimraw); p=E/'proposal';p.mkdir(exist_ok=False)
groups=('source5_before','test6_before','finite_companion4_before')
files={k:v for group in groups for k,v in claim[group].items()}
for name,info in files.items():
    raw=(E/'preflight/before/P5_owner'/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==info['sha256'],name
    for stage in ('base','target'):
        target=p/stage/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
receipt={'at':datetime.now(timezone.utc).isoformat(),'claim_sha256':hashlib.sha256(claimraw).hexdigest(),'allowed15':files,'root_sync_invocation':{'unified_session':73287,'status':'PENDING_AT_CACHE_AUTHOR_START_ROOT_FOLLOWS_TERMINAL','mirror_credit':False,'no_lock_override':True},'scope':'CACHE PROPOSAL only. All target15 initialized from immutable public P5 preflight snapshots. No physicalsource/index/HF/PR/branch/nativeconsumer edit.'}
(p/'BEGIN.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proposal':str(p),'files':len(files),'claim':'cc5f5e49','sync':'PENDING/no mirror credit'},ensure_ascii=False))
