"""Close the small directory window and release only the first new native observer."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
U=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1'
N=Q/'stack-location-v1/output-preserve-v1'
NX=Path('//?/' + N.as_posix())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(NX/'OUTPUT_PRESERVE_FROZEN.json')=='d5f1ef5c3a2bda0c6672cdb46409db40675d30b0f96daaaaeeb2a04872f491bf'
assert sha(NX/'E11_STACK_OUTPUT_PRESERVE_FIXED_REVIEW.json')=='3c08f3e339d9c0d3b14789a445690bd47e401a877a39825a0dd4cd884df7996e'
pg=json.loads((NX/'current-pregate/RESULT.json').read_bytes())
assert pg['head']=='0eac5bc009738788d1390eb89ed966f07025ad3a' and pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact']
producer=json.loads((U/'ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json').read_bytes())
noop=json.loads((U/'ROOT_ACTUAL_DIRECTORY_NOOP.json').read_bytes())
assert producer['exit']==noop['exit']==0
assert noop['status']=='ACTUAL_ORIGINAL_IDS_AND_FRESH_ABSENCE_JOINED_NO_DEPLOY_OR_ROLE_ACCEPTANCE'
p=NX/'STACK1.json'
assert not p.exists()
p.write_text(json.dumps(['tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_stack_location_diagnostic'],indent=2)+'\n',encoding='utf-8')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
hf=R/'docs/HANDOFF.md'
s=hf.read_text(encoding='utf-8')
paras=s.split('\n\n')
matches=[i for i,v in enumerate(paras) if v.startswith('ANSWER ') and 'PR170 FIRSTnativeNEW30 actual30PASS' in v[:250]]
assert len(matches)==1
paras[matches[0]]=f'ANSWER {stamp} TO ROOT: ACTUAL directory-onlyproducer0/9c9c67aa matchedoriginaldata66304:22549396/1000:1000/0750; createdONLYxfer66304:27399923 andkit66304:27399924/1000:1000/0755, no partialdebt. ReviewedreadonlyNoOp0/{sha(U/"ROOT_ACTUAL_DIRECTORY_NOOP.json")} joinedSAMEoriginal3IDs+dataBeforeAfter, actual6final/sync-new/sync-prev filesABSENT/xferonlykit/kitempty/si9bABSENT. Shortdirectoryreservation CLOSED/.3ordinaryqueue released; exactlytwoemptydirsretainedowned, no image/RSCcopied/noRoleRoot/RouterOS/startACK. PR170nativeNEW30PASS012c+formal1894PASS1f150 andUreviewd69c held; allremoteFILES onlyfuturegoverneddeployer afterfresh/no-op andseparateRootfileACK. Filetransfer DEFERRED untilnewPAPERobserver terminal toavoidtimingI/Oconfound, andoriginalsync/deploylockstillmandatory. NewtargetHCactualU1HOLD unchanged beforeANYU2/probe/roleSTART; finalP6acceptanceOPEN.'
s='\n\n'.join(paras)
marker='## Now (current entries only)\n\n'
assert s.count(marker)==1
entry=f'ANSWER {stamp} TO ROOT/E11: Metadataobserver successor0eac5bc009738788d1390eb89ed966f07025ad3a/tree64a37644/packetd5f1/old04dde5ee preservedUNRUN. SAMEb45outputfinding CLOSED0_SOURCE_ONLY3c08; stdlibactualoriginalsameID/goodsubjectValueError/restoredpositive, static+PAGE7GREEN. CurrentdefaultPG0/CLEAN/public2563RAW+all2564Gitmetadataheld/207paths; initial04PGWin206 BEFOREN/F/runtime preserved, RootWFIO0f479compile+456charproof thenactualsuccessorPG realGREEN/no3da845changes. RootRELEASES FIRSTnewONE nativeDIAG-PAPER-STACK0EAC-ARM-A ownrun-paper-stack0eac-arm/fixed.3/845diagnostic, originalPAPERsubject allasserts/flagsOFF/masks14/61peers/120s watchdog/budgets held, ownsampler2s/max24/PythonmetadataONLY/131072cap+overflowUNKNOWN/threadownsFD/mainreadONLYafterjoin. Root .3quietdiagnosticinterval: nofilecopy/othernative/Rolewindow untilterminal. Sourcecause/performance/PRIMARY/fill/default/phaseacceptance remainUNKNOWN/OPEN; original7861failure andqualified71native5902 held, no71replay.\n\n'
s=s.replace(marker,marker+entry,1)
lines=s.splitlines()
for prefix,value in [
('| P5 current PAPER consumer integration |','| P5 current PAPER consumer integration | Root nativeobserver / UIDSourceheld / E11reviewCLOSED / win-naji | Originalc446PAPER1FAIL7861/CLEAN/3pagesof14/coverage0/noP4PRIMARYfill, causeUNKNOWN. Observer0eac/d5f1/SAME3c08/static+PAGE7/defaultPG0 held, FIRSTnewONE DIAG-PAPER-STACK0EAC-ARM-A released/fixed.3quiet/nofiletransfer. Native71PASS5902 notrerun/localprivateexclusiondebt unchanged; originalflags/masks/watchdog/61peers/budgets/asserts held. |'),
('| P6 Route B rendered RouterOS kit and closed driver protocol |','| P6 Route B rendered RouterOS kit and closed driver protocol | Root01a187fc / win-naji | Current1d335local+335native/c4image9d92/S1census23/reviewsheld. UserU0/logbackup+4096 complete; fullyrendered01c76/Stage1f4b8 unexecuted/targetHCactualU1HOLD. Deployer1894local+NEW30native acceptedboundedDEVfixture, exactdirectory-onlyACK7b3c nowexecutedproducer0/9c9c+NoOp0/originalIDsjoined/only2emptydirs. Shortdirectorywindowclosed, filetransferpendingRootACK+governeddeployerlock andPAPERquietinterval. No image/RSCcopy/RoleRoot/start/finalACK/fullphaseclaim; actualP0/SafeBox/lifecycle/finaltrain/gates/merge/release/deploy/acceptanceOPEN. |')]:
    hits=[i for i,v in enumerate(lines) if v.startswith(prefix)]
    assert len(hits)==1
    lines[hits[0]]=value
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
p=R/'AGENTS.md'
rules=p.read_text(encoding='utf-8')
marker='## 5. Before you stop (or when a usage limit is near)'
assert rules.count(marker)==1 and '(85)' not in rules
rules=rules.replace(marker,'(85) A diagnostic reporter preserves an already active subject exception even if fallback output fails. Capture the active exception before reporting; reporting failure without a subject still fails, and best-effort fallback suppression applies only while the original exception is active. Exercise closed-output ValueError and restored output using actual stdlib streams; never replace or hide the original failure.\n\n'+marker,1)
p.write_text(rules,encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
for args in [['add','docs/HANDOFF.md','AGENTS.md'],['commit','-m','Record actual test directories and release first native stack observer'],['push','origin','main']]:
    subprocess.run(g+args,cwd=R,env=env,check=True)
