"""Preserve process failure and continue the measured native path, without a whole-gate bypass."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1'
QN=Path('//?/' + Q.as_posix())
p=QN/'original-paper-preflight-v1/UID_ORIGINAL_PAPER_PREFLIGHT.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='6ab5c2ce89f640bd17e36e144ee3161f11bc20ca22a5bc09b92468a0e8c381c1'
selected=QN/'PAPER1.json'
assert not selected.exists()
selected.write_text(json.dumps(['tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt'],indent=2)+'\n',encoding='utf-8')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
hf=R/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
paras=text.split('\n\n')
found=[i for i,v in enumerate(paras) if v.startswith('ANSWER ') and 'PR170 actual failed1-onlylocal' in v[:250]]
assert len(found)==1
paras[found[0]]=f'ANSWER {stamp} TO ROOT: PR170 Source9f346/doc6e9e actual original1893PASS1FAIL+repaired1PASS5eb0 preserved; composedDIAGNOSTICreceipts doNOTqualify currentwholeaffected entry. Root started intermediate GATE-P6-DEPLOY6E9E tooearly: UNQUALIFIED_PROCESS/no gate/merge acceptance, onlyown2Dockerlabels/IDs/sourceMount verified+stopped, currentrunningowned0; ownerwrapper finalcleanup/partiallogs retained notyetclaimedCLEAN. StopcheckR1 incorrectlytested docker ps -a absence while stoppedmetadata retained; actualrunningcheckempty, no repeatedstop/PIDkill/router/power action. Root restores ONEFINALTRAIN policy: no intermediatewholegate now. Next exact6e9e defaultPG+formalwhole4affectedlocalreceipt (nodiagnostic) before anyqualifiedfixturetooluse; no1893or1flagpromotion. DevelopmentCLI mayserve governedthrowawaytestfixture onlyafter actualcurrentfocused/native/sourcequalification; it remainsUNMERGED/deployedproductunchanged/finaltrainmerge+gates mandatory, no false standalone-main prerequisite or inventedurgentexception. Livewatchlock stillmandatory/nooverride; actualtransfer/RootACK/window/phase6OPEN.'
text='\n\n'.join(paras)
new=f'ANSWER {stamp} TO ROOT: RELEASE originalfinancialPAPER ONE actual676failedscenario onexactc4468f32/treeda52 costOFF, DIAG-PAPER-ROWC446-ARM-A ownrun-paper-rowc446-arm/fixed.3/official845diagnostic. Actualqualifiednativewhole71PASS5902/CLEAN/complete+removed/public2563/secretnameREFUSED1 +currentdefaultPG0/SAMEreview9541. UIDboundedinputpreflight6ab5c2ce: originaltestsolebodydelta observe_cost=False→moduleflag defaultFALSE/contributorFALSE, alloriginalassertions+8actualprimary/horizon/repeat/readiness/full61peerhelpersASTexact676, originalOMSdebt/functionalbudgets held; originalPAGE7guard againBEFOREcourier. No addeddiagnostic/masks/latecapture/fakecurrent/grant/clock/peer/timeout/assertweakening. Original6761FAIL1teardownERROR/c4feb4d8 and localprivateexclusiondebt retained; next actualnativefrontier/cleanup/result, no performance/PRIMARY/result/default/fullphase claim beforemeasurement. .3ordinaryqueueFREE/noRolewindow/.4/.5jobs.\n\n'
marker='## Now (current entries only)\n\n'
assert text.count(marker)==1
text=text.replace(marker,marker+new,1)
lines=text.splitlines()
i=[i for i,l in enumerate(lines) if l.startswith('| P6 governed SI9 test fixture deploy manifest |')]
assert len(i)==1
lines[i[0]]='| P6 governed SI9 test fixture deploy manifest | Rootqualification / win-naji; DRAFTPR170 | Source9f/doc6e; actualold1893+repaired1 retainedDIAGNOSTICfacts, no currentwholeaffectedqualification. PrematureintermediateGATE6e9e UNQUALIFIED_PROCESS/stoppedown2containers/running0/ownerfinalcleanup pending. Next exact6e PG+formal4affectedlocal/native boundedtoolqualification; restoreONEFINALTRAIN/no newintermediatewholegate or flagpromotion. Governedtestfixture-only tooluse doesnotmeanmerge/productdeploy; finaltrain review/gates/merge mandatory. Ureviewd69c/assets0/carrierc829/no bootstrap/transfer/ACK/window/livewatchLOCK_HELD. |'
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
p=R/'AGENTS.md'
rules=p.read_text(encoding='utf-8')
marker='## 5. Before you stop (or when a usage limit is near)'
assert rules.count(marker)==1
assert '(82)' not in rules and '(83)' not in rules
addition='(82) A diagnostic receipt, or a union of diagnostic passes across a repair, is not the required current scope-qualified affected leg. Preserve those facts, run the unchanged receipt tool without --diagnostic on the actual full affected set, and follow ONE-FINAL-TRAIN; do not start an intermediate whole gate to compensate for missing qualification. Explicitly qualify doc-carrier inputs before reusing any preflight.\n\n(83) After stopping an exactly identified owned Docker job, distinguish running state from retained stopped-container metadata. A successful stop does not prove removal; inspect running state, then join the original owner cleanup result before claiming retired. Never repeat a stop or touch another job because docker ps -a still lists a stopped container.\n\n'
rules=rules.replace(marker,addition+marker,1)
p.write_text(rules,encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
subprocess.run(g+['add','docs/HANDOFF.md','AGENTS.md'],cwd=R,env=env,check=True)
subprocess.run(g+['commit','-m','Correct premature whole gate and continue qualified native PAPER path'],cwd=R,env=env,check=True)
subprocess.run(g+['push','origin','main'],cwd=R,env=env,check=True)
