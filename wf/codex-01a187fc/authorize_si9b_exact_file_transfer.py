"""Concrete reviewed file-only lease; production/RouterOS/role execution stays outside it."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
U=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
T=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1'
F=R/'.claude/worktrees/run-p6-deploy6e9e-affected-a'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before=json.loads((T/'doc-carrier-pregate/AFTER.json').read_bytes())
cli=F/'scripts/sync_state.py'
assert sha(cli)==before['files']['scripts/sync_state.py']['sha256']
candidate=R/'.cache/sync-router/si9b-stage1-9d92eeda.json'
assert sha(candidate)=='f04d3e6120721af1585f26e400e6c796c810954255062d7520d6c4226602f019'
manifest=json.loads(candidate.read_bytes())
assert manifest['host']=='trader@172.31.0.3' and manifest['port']==22 and manifest['auto_deploy'] is False
assert [row['dst'] for row in manifest['entries']]==['/data/si9b-xfer/trader-vps-si9b-arm64.tar','/data/si9b-xfer/kit/01-setup.rsc']
assert sha(R/'.cache/sync-router/manifest.json')=='31f9a1d26ad9aeceaab1f04351b2f213017d6e0ccbde8626328946f531bf8f9c'
assert sha(T/'DIAG-P6-DEPLOY6E9E-ARM-A/ROOT_ACTUAL_RESULT.json')=='012c221de1e501f5213e02776eb86a5fc88c96815e19713e99eba8e67b927522'
assert sha(T/'PRE-P6-DEPLOY6E9E-A/ROOT_ACTUAL_RESULT.json')=='1f150e8ce2f6137654ad1c679cf42add1c61680f3c7c1acf46a6745054eb6d07'
noop=json.loads((U/'ROOT_ACTUAL_DIRECTORY_NOOP.json').read_bytes())
assert noop['status']=='ACTUAL_ORIGINAL_IDS_AND_FRESH_ABSENCE_JOINED_NO_DEPLOY_OR_ROLE_ACCEPTANCE'
ack={'format':'root.si9b.exact-file-transfer-ack.v1','utc':datetime.now(timezone.utc).isoformat(),
     'owner':'E11 execution / Root scope authority / win-naji','target':'trader@172.31.0.3:22',
     'scope':'ONLY_TWO_PUBLIC_TEST_FIXTURE_FILES_THROUGH_EXISTING_GOVERNED_DEPLOYER',
     'qualified_development_source':{'head':before['head'],'tree':before['tree'],'worktree':str(F),'cli_sha256':sha(cli)},
     'candidate_relative':'.cache/sync-router/si9b-stage1-9d92eeda.json','candidate_sha256':sha(candidate),
     'default_manifest_sha256':'31f9a1d26ad9aeceaab1f04351b2f213017d6e0ccbde8626328946f531bf8f9c',
     'native30_sha256':'012c221de1e501f5213e02776eb86a5fc88c96815e19713e99eba8e67b927522',
     'formal1894_sha256':'1f150e8ce2f6137654ad1c679cf42add1c61680f3c7c1acf46a6745054eb6d07',
     'review_sha256':'d69cf9fa9607850613409b8a28bb76a6d91e527c32c3f5f51016e2084593273b',
     'original_directory_ids':noop['expected_original'],
     'files':[
         {'dst':'/data/si9b-xfer/trader-vps-si9b-arm64.tar','bytes':168741376,'local_sha256':'9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c','remote_after':'metadata-only; NO content read/hash'},
         {'dst':'/data/si9b-xfer/kit/01-setup.rsc','bytes':15257,'sha256':'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb','remote_after':'bounded small hash; no body output'}],
     'mandatory':'Fresh reviewed readonly no-op joins originalIDs/all6 absent immediately before EXACT SINGLEdeploy. Existing lock/test-before-copy/after/rollback all remain. Any existing/partial file HOLD, no dryrun/retry/adoption/manualSCP/lockoverride/PID action.',
     'postcondition':'Actual after/post readonly metadata must join ORIGINAL data+xfer+kit IDs; selfcaptured after output alone insufficient. Preserve actualpartial/rollback evidence.',
     'Root_role_RouterOS_RSC_execution_start':'NOT_AUTHORIZED; created-stopped U1 target HC adoption HOLD before any U2/probe/roleSTART',
     'full_remote_tar_hash':'ONLY later governednativeprepare under existing projection guard',
     'queue':'Root keeps P5 native timing workloads idle from deploy intent through terminal; static/source work maycontinue',
     'completion':'PR170 remainsDRAFT/unmerged; this is boundeddevelopmentfixturetransport, notproductionrelease orphaseacceptance'}
p=U/'ROOT_FILE_TRANSFER_ACK.json'
assert not p.exists()
p.write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'
s=hf.read_text(encoding='utf-8')
marker='## Now (current entries only)\n\n'
assert s.count(marker)==1
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} RELEASED TO E11: UserexplicitdedicatedP6owner; RootISSUES exactFILE-ONLYACK {sha(p)} atU/ROOT_FILE_TRANSFER_ACK.json. ExistingqualifiedCLI6e9e/frozenrun-p6-deploy6e9e-affected-a --repo canonicalR --yes --manifest canonicalcandidatef04d, SINGLEinvocation ONLYafterfreshreadonlyNoOp originaldata/xfer/kitIDs/all6filesABSENT. Exactlytar9d/168741376 +01c76/15257 throughgoverneddeployer; originaltests/lock/after/rollback enforced, no manualSCP/dryrun/retry/adopt/override. LOCK_HELD⇒no actualtransfer/HOLD/report, notforce. PostoriginalIDjoinmandatory; tarAFTERmetadataONLY/fullremotehash ONLYlaternativeprepare. Source/defaultprod12manifest31f9 held; no RSC/RouterOS/role/probe/startACK, targetHC U1HOLD unchanged. RootP5sourcefix/analysis continueswithONEhelper; no newP5native timing job acrossP6deployintent→terminal. CurrentPAPERobserver0eac terminal1FAIL1ERROR/cf055/CLEAN/complete+removed; actualstackdiagnosis1110d613 incomplete10mainobservations/overflowUNKNOWN, no acceptedPAPERorder. Parentreadonly7db7 nowHOLD; 269commitNOTPID/currentmainproducerpresent/test325absent/cleanupunowned debt, oldproducer-missingclaim supersededwithout4PASSreplay.\n\n'
s=s.replace(marker,marker+entry,1)
lines=s.splitlines()
prefix='| P6 Route B rendered RouterOS kit and closed driver protocol |'
hits=[i for i,v in enumerate(lines) if v.startswith(prefix)]
assert len(hits)==1
lines[hits[0]]=prefix+' E11 soleP6transferowner / Root scope / win-naji | Current1d335x86+335native/c4image9d/S1census23/U0+log4096/Stage1rendered01c76 allheld. Actual2emptydirs9c9c+NoOp0 originalIDsjoined; file-onlyRootACK issued forSINGLEgovernedCLI6e9e afterfreshNoOp. Actualcopy pending/deployerlockmandatory; no manualfile/Root/RSC/RouterOS/start action. U1targetHC/P0/rolelifecycle/finaltrain/gates/merge/release/deploy/phaseacceptanceOPEN. |'
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
for args in [['add','docs/HANDOFF.md'],['commit','-m','Assign dedicated phase six execution and authorize exact governed fixture transfer'],['push','origin','main']]:
    subprocess.run(g+args,cwd=R,env=env,check=True)
print('ROOT_FILE_TRANSFER_ACK_SHA256',sha(p))
