"""Concrete Root lease for the reviewed non-root two-directory fixture producer only."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
U=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
T=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(T/'DIAG-P6-DEPLOY6E9E-ARM-A/ROOT_ACTUAL_RESULT.json')=='012c221de1e501f5213e02776eb86a5fc88c96815e19713e99eba8e67b927522'
assert sha(T/'PRE-P6-DEPLOY6E9E-A/ROOT_ACTUAL_RESULT.json')=='1f150e8ce2f6137654ad1c679cf42add1c61680f3c7c1acf46a6745054eb6d07'
assert sha(U/'RECON_GOVERNED_STAGE1_TRANSPORT_REVIEW.json')=='d69cf9fa9607850613409b8a28bb76a6d91e527c32c3f5f51016e2084593273b'
assert sha(U/'directory_bootstrap_DRAFT.py')=='0d3c9592a0eb93ee74e4280afb394d745919d82ec6bd5c29279be683ab87ede0'
actual=json.loads((U/'ROOT_CURRENT_CARRIER_READONLY_IDENTITY.json').read_bytes())
assert actual['exit']==0 and actual['actual']['hostname']=='trader-test'
ack={'format':'root.si9b.directory-only-ack.v1','utc':datetime.now(timezone.utc).isoformat(),
     'owner':'Root / current P5-P6 closure / win-naji',
     'scope':'ORIGINAL_Q9_GOVERNED_NONROOT_THROWAWAY_TEST_FIXTURE_DIRECTORIES_ONLY',
     'target':'trader@172.31.0.3:22','uid_gid':[1000,1000],
     'script_sha256':sha(U/'directory_bootstrap_DRAFT.py'),
     'source_review':sha(U/'RECON_GOVERNED_STAGE1_TRANSPORT_REVIEW.json'),
     'actual_deployer_local':sha(T/'PRE-P6-DEPLOY6E9E-A/ROOT_ACTUAL_RESULT.json'),
     'actual_deployer_native':sha(T/'DIAG-P6-DEPLOY6E9E-ARM-A/ROOT_ACTUAL_RESULT.json'),
     'allowed_directories':['/data/si9b-xfer','/data/si9b-xfer/kit'],
     'original_data_point':actual['actual']['data'],
     'guards':'exact header UID/GID/platform/version/hostname; nofollow original data FD/name owner0750 beforeafter; si9b+xfer absent; exactly two mkdir, intents+createdIDs+partialHOLD',
     'file_transport':'NOT_AUTHORIZED_BY_THIS_ACK; only existing governed sync_state deploy after separate fresh no-op/Root disposition',
     'role_root_routeros_image_start':'NOT_AUTHORIZED; target HC U1 remains HOLD before any U2/role/probe start',
     'reservation':'short directory-preparation .3 ordinary queue reservation only; no role window',
     'failure':'Any partial/mismatch/uncertainty HOLD, preserve returned IDs; no automatic retry/adoption/chown/delete',
     'bounded_tool_use':'qualified development fixture tool source only, PR170 remainsDRAFT/unmerged/finaltrain obligations retained'}
p=U/'ROOT_DIRECTORY_ONLY_ACK.json'
assert not p.exists()
p.write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
marker='## Now (current entries only)\n\n'
assert text.count(marker)==1
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO ROOT: PR170 FIRSTnativeNEW30 actual30PASS/5.5s/CLEAN/all2487RAW+metadata/012c221d/complete+removedTRUE; formalcurrent4local1894PASS1f150 +SOURCEreviewsheld. Root boundedqualifiedDEVfixturetooluse accepted, notMERGED/productdeploy/finalphase. RootISSUES exactdirectory-only ACK {sha(p)} forreviewed0d3c script ontrader@.3 UID/GID1000: mkdirONLY/data/si9b-xfer andkit afterfixedheader/originaldata0750/freshABSENT. Shortordinary.3 directoryreservation OPEN untilactualproducer+NoOp; no newnative acrossit. CreationIDsUNKNOWN untilreceipt; anypartialHOLD/no retry/adopt/chown/delete. Originaldatafixedpointc829 [66304,22549396,1000,1000,488] willbejoinedtoactualreceipt; filetransfer/RoleRoot/RouterOS/startACKNOTgranted, targetHC U1beforeanyU2/start stillHOLD. AllremoteFILES remainonlygoverneddeployer/freshsingleinvoke/actualtarhashonlynativeprepare; livewatchlockNOTcleared. 0eacobserverPGcurrentlyRUNNING/localstaticONLY; queues remaincoordinated.\n\n'
text=text.replace(marker,marker+entry,1)
lines=text.splitlines()
prefix='| P6 Route B rendered RouterOS kit and closed driver protocol |'
idx=[i for i,l in enumerate(lines) if l.startswith(prefix)]
assert len(idx)==1
lines[idx[0]]=prefix+' Root01a187fc / win-naji | Current1d controls335local+335native/sourceheld; actualbuiltc4/image9d92/S1census23GREEN; safeU0kit/rootTag fixes reviewed/bodyheld. ActualuserU0/logbackup+4096 complete/carrier*4/data*5/imagef4, newtargetHCactualU1HOLD. Fullyrenderedcreate-only01c76/Stage1f4b8 remainsunexecuted. Deployerformal1894local+new30native qualifiedboundedfixture; directory-onlyRootACK nowissued/shortqueuewindow, actualcreationIDs/NoOp pending. No remote image/RSC/RoleRoot/start/finalACK; actualfiletransfer+P0/SafeBox/lifecycle/gates/finaltrain/deploy/acceptanceOPEN. |'
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
for args in [['add','docs/HANDOFF.md'],['commit','-m','Authorize only the reviewed non-root test transfer directories'],['push','origin','main']]:
    subprocess.run(g+args,cwd=R,env=env,check=True)
print('ROOT_DIRECTORY_ONLY_ACK_SHA256',sha(p))
