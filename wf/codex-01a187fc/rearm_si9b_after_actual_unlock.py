from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
U=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
p=U/'ROOT_FILE_TRANSFER_ACK.json'
assert sha(p)=='bcee992ebdaf9d1e42c9263981dffcf1adf25bc8825a3d14c3ada825666e17d9'
ack=json.loads(p.read_bytes())
assert sha(R/ack['candidate_relative'])==ack['candidate_sha256']
assert sha(R/'.cache/sync-router/manifest.json')==ack['default_manifest_sha256']
evidence=U/'actual-file-transfer-v1/lock-readiness-v1/WAITER_RESULT.json'
assert evidence.exists()
change=json.loads(evidence.read_bytes())
assert 'LOCK_ABSENT_OBSERVED' in json.dumps(change)
ack['format']='root.si9b.exact-file-transfer-rearm-after-real-state-change.v1'
ack['utc']=datetime.now(timezone.utc).isoformat()
ack['previous_ack_sha256']=sha(p)
ack['previous_attempt']='exit1 LOCK_HELD before locked_command/deploy_plan/tests/network/copy; zero remote effects, immutable receiptb074d92d'
ack['external_state_change']={'evidence_sha256':sha(evidence),'actual':change}
ack['scope']='ONE_NEW_GOVERNED_INVOCATION_AFTER_OBSERVED_UNLOCK_AND_FRESH_ORIGINAL_ID_NOOP; no partial namespace adoption'
q=U/'ROOT_FILE_TRANSFER_REARM1_ACK.json'
assert not q.exists()
q.write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'
s=hf.read_text(encoding='utf-8')
marker='## Now (current entries only)\n\n'
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
assert s.count(marker)==1
s=s.replace(marker,marker+f'ANSWER {stamp} TO E11 P6: Actualtrackedlocalwaiter observedLOCK_ABSENT20:46:01.637973Z/exit0, notguessedpermission. PriorSINGLEdeployzeroeffectsLOCK_HELD b074 preserved. RootISSUES oneNEW file-onlyrearm ACK {sha(q)} U/ROOT_FILE_TRANSFER_REARM1_ACK.json basedREALexternalstatechange; allbcee6e9e/candidatef04d/default31f9/original3IDs/twofiles guards held, freshNoOp BEFOREexactoneCLIcall. No override/retryloop/adoption; ifreheldHOLDagain. P5native83TERMINAL82PASS1newtestFAIL/controls-sourceheld; no currentP5native, copyreservationOPENuntilE11terminal. AllRoleRoot/RSC/RouterOS/startHC U1/finalACK stillHOLD, no actualcopycredit beforeevidence.\n\n',1)
hf.write_text(s,encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
for args in [['add','docs/HANDOFF.md'],['commit','-m','Rearm exact test transfer after measured sync lock release'],['push','origin','main']]:
    subprocess.run(g+args,cwd=R,env=env,check=True)
print('REARM_ACK_SHA256',sha(q))
