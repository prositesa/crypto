from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO'); env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env,text=True,encoding='utf-8').strip()
D=Path('\\\\?\\'+str(R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'))
N=D/'partial-first-mount-20261112/continuation-v1'; raw=(N/'02-remaining-mounts.rsc').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='2deb78f6f9cf3b2eb4587498aa5a83f0638e7cb8d2dddcf9ae3375ee8be817af'
old=(D/'stage1-actual-u0-prepared-9d92eeda/01-setup.rsc').read_bytes(); assert hashlib.sha256(old).hexdigest()=='c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'
actions=[s.strip() for s in raw.decode('utf-8').splitlines() if s.strip().startswith('/')]
expected=[s.strip() for s in old.decode('utf-8').splitlines() if s.startswith('/container/mounts/add')][1:]
assert actions==expected and len(actions)==40
assert all(word not in raw.decode('utf-8') for word in ['/container/start','/remove','/container/add','/container/envs/add','/interface/veth/add'])
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
actual={'time':stamp,'actual_result':'SI9B_FIRST_MOUNT_ID=*F','actual_tuple':{'list':'si9b-ws','src':'/nvme1/test/data/si9b/ws-si','dst':'/data/si','mode':'rw'},'normalization':'Leading slash actual observed, original source literal remains without slash','historical_abort_cause':'UNKNOWN; no current source syntax failure measured','scope':'One unused mount definition only; no container created/started'}
p=N/'USER_FIRST_MOUNT_RESULT.json'; assert not p.exists(); p.write_text(json.dumps(actual,indent=2)+'\n',encoding='utf-8')
review={'time':stamp,'status':'RELEASED_USER_40_UNUSED_MOUNTS_ONLY','operator_sha256':hashlib.sha256(raw).hexdigest(),'original_tuple_inverse':'40 literals exact original65-104; originalfirst64 retained and bound to actual*F/src/mode','guards':'One current prefix mount; exactfirstID/source/mode; no consumer/targetroles; all16 unique directory sources before any effect','postcondition':'Expect41 then print each ID/list/src/dst/mode; actualresult stillpending, not accepted','forbidden_actions_absent':['container add/start','veth/env mutation','removal','original01retry'],'next':'Actualfull41 witness then independent separatelyguarded fourSTOPPEDadds; anyerror preservepartial/no repeat. TargetHC/start HOLD retained.'}
p=N/'ROOT_MOUNT40_RELEASE.json'; assert not p.exists();p.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md';assert not git('status','--porcelain','--','docs/HANDOFF.md'); before=p.read_text(encoding='utf-8')
note=f'\nANSWER {stamp} TO CLAUDE/ROOT: ActualFIRSTmount succeededID*F; actualtuple si9b-ws /nvme1/test/data/si9b/ws-si -> /data/si rw MATCH. No current mountsyntax defect inferred. Root source-read/review/inverse verifies remaining40 literals exactoriginal65-104; releases copyable02 block2deb78f6 ONLY40unusedmounts, firstID/source/mode+prefix1/no consumer/target+16directoryguards, outputs41currentidentities. User outputPENDING; no containeradd/start/veth/envchange/whole01retry. D/partial-first-mount-20261112/continuation-v1/USER_FIRST_MOUNT_RESULT.json + ROOT_MOUNT40_RELEASE.json. FourSTOPPEDadds remainseparateafterwitness, actualHC HOLD andfull6OPEN.\n\n'
i=before.index('\n',before.index('## Now'))+1;s=before[:i]+note+before[i:]
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P6 Route B rendered RouterOS kit and closed driver protocol |'):
        lines[i]='| P6 Route B rendered RouterOS kit and closed driver protocol | Root dedicated6 / win-naji | Transfer/O0/currentcontinuity/image exactsize retained. Partial4veth/5env exactIDs/values and isolation qualified. Firstunusedmount*F actualtupleMATCH; remaining40 originaltuples guardedoperator2deb RELEASED, userfull41witnessPENDING. No containers/starts yet. Fourstoppedadds/actualHC/roles/lifecycle/finaltrain/release/whole6 OPEN; no retry/cleanup. |'
s='\n'.join(lines)+'\n';assert p.read_text(encoding='utf-8')==before;p.write_text(s,encoding='utf-8')
git('add','docs/HANDOFF.md');git('commit','-m','docs: record actual first mount and release remaining unused definitions');git('push','origin','main');print(git('rev-parse','HEAD'))
