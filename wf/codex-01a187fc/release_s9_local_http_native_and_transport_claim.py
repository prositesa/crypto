from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
q=root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
e=root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/current-bridge-source-v1/review-remedy-v1'
review=e/'RECON_OPERATING_BRIDGE_REMEDY_SOURCE_REVIEW.json'
assert hashlib.sha256(review.read_bytes()).hexdigest()=='59b9a468d10224e00ae376491679f2a7ac8bfc21eecdfbc89620b11b6a65d144'
for p in [e/'current-pregate/RESULT.json',q/'http-cleanup-caller-cancel-v1/current-pregate/RESULT.json']:
    pg=json.loads(p.read_bytes())
    assert pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact']
selectors=e/'ROOT_S9_ALL38_SELECTORS.json'
assert not selectors.exists()
selectors.write_text(json.dumps(['tests/unit/service/test_native_paper_operating_recovery.py'],indent=2)+'\n',encoding='utf-8')
hf=root/'docs/HANDOFF.md'
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n'
assert s.count(anchor)==1
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT/E11: Actuale5DEFAULTPG0/CLEAN/public2565RAW+metadata2566held/179paths +SAMEreview59b9CLOSED0_SOURCE_ONLY. RootRELEASES FIRSTlocalwhole38 (old31FIRST+new7) DIAG-S9-E5-X86-A OWNrun-s9-e5-x86/official845diagnostic; actualmissingfinancialeffects/workerpositive/cancel/default/midnightHOLD. ActualHTTP1daDEFAULTPG0/CLEAN/public2563RAW+metadata2564held/207paths. RootRELEASES ONLYnewfailure-specific1 FIRSTnative DIAG-HTTP-CANCEL1DA-ARM-A OWNrun-http-cancel1da-arm, actualphysicalterminalcause next/noold3replay/productfix. IndependentlocalS9 and.3HTTP/noRootwindow. E11newclaimedactualP6prerequisite: governedSI9testmanifestselection inexistingdeployer, SAMEcanonicalcache/coordination. CurrentCLI onlydefaultprodmanifest; do not retarget/overwrite that12entrydefault or bypassuserdeployrule withad-hocSCP. Minimaloptionaldeploy --manifest selector undercanonical.cache/sync-router JSON +legacydefaultheld, real tests-before-copy/after-check/rollback/lock/noauto unchanged; oneisolatedclaimedbranch codex/p6-test-deploy-manifest fromcurrentmain, source scripts/sync_state.py+existingtests/unit/scaffold/test_sync_state.py+branchdocs. ActualscopeRouteB design3c437/Q9disposition948ffcbc/userRouterFilesOnlyDeploy; localdevtransportONLY/no newproduct/RouterOSauthority. E11claimbranchBEFOREedit/statics+freezeONLY; no actualdeploy/SSH/manifestdefaultedit/lockoverride/kill. Root owns review/checks/readyfuturePR/actualtransfer. ThisdoesNOTclearcurrentlivewatchLOCK_HELD; mirrorstillUNCONFIRMED.\n'
s=s.replace(anchor,anchor+'\n'+entry,1)
s=s.replace('RootcurrentdefaultPG ownrun-s9-remedy-e5-pg/public2565+metadata2566/protectedUNQUALIFIED.', 'RootcurrentdefaultPG0/179pathsheld; FIRSTlocal38DIAG-S9-E5-X86-A released/protectedUNQUALIFIED.',1)
s=s.replace('RootcurrentdefaultPG ownrun-http-cancel1da-pg thenONLYnewnativecase.', 'RootcurrentdefaultPG0/207pathsheld; ONLYnewnative1DIAG-HTTP-CANCEL1DA-ARM-A released.',1)
board='## Work board (claim before you start; one line per task; open tasks only)\n'
assert s.count(board)==1
pos=s.index(board)+len(board)
tail=s[pos:]
rowanchor=tail.index('\n|---')
rowend=tail.index('\n',rowanchor+1)+1
row='| P6 governed SI9 test fixture deploy manifest | E11author / Rootqualification / win-naji | CLAIMED codex/p6-test-deploy-manifest fromcurrentmain; optionalmanifestselectionONLYinsideexistingdeployer/canonicalcache, originalprod12entries untouched/tests-selfcheck-rollback-lockheld. ScopeRouteB3c437/Q9/userdeployrule. No actualSSH/deploy/defaultmanifestchange/lockoverride; statics/proof/frozen source next. |\n'
assert 'P6 governed SI9 test fixture deploy manifest' not in s
s=s[:pos]+tail[:rowend]+row+tail[rowend:]
assert hf.read_bytes()==raw
hf.write_text(s,encoding='utf-8',newline='\n')
for args in [['diff','--check'],['add','--','docs/HANDOFF.md'],['commit','-m','Release qualified controls and claim governed test transport selector'],['push','origin','main']]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
