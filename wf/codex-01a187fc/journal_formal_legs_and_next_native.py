"""Record actual qualified affected results, not the discarded whole-gate annotation."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
T=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1'
S=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/local-snapshot-name-v1'
for p, digest, counts in [(T/'PRE-P6-DEPLOY6E9E-A/ROOT_ACTUAL_RESULT.json','1f150e8ce2f6137654ad1c679cf42add1c61680f3c7c1acf46a6745054eb6d07',{'passed':1894}), (S/'PRE-P56-SNAPSHOTF407-A/ROOT_ACTUAL_RESULT.json','8cc807eb34d235e3cab96e1f53f2a240f98bceb5b150e89c9054be80a85f9934',{'passed':1923,'skipped':1})]:
    assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
    d=json.loads(p.read_bytes())
    assert d['exit']==0 and d['outcomes']==counts and isinstance(d['scope'],dict) and d['scope']['delta'] is False
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
deploy=f'ANSWER {stamp} TO ROOT: PR170 exactdoc6e9e/source9f defaultPG0/SAMEffaa+e310SOURCEclosed: FIRSTFORMALCURRENT4affectedA TERMINAL1894PASS/425.2s/CLEAN/all2487RAW+metadataheld/1f150e8c, actualreceipt scope.required exactlycurrent4paths/deltaFALSE/no diagnosticflag. Original00a1893PASS1FAIL+failed1-only5eb0 preservedNOTupgraded. RootRELEASES FIRSTnativeNEW30cases/10AST-newtestnodes DIAG-P6-DEPLOY6E9E-ARM-A ownrun-p6-deploy6e9e-arm/fixed.3/original845diagnostic; legacydefault/lock/test-before-copy/rollbacklocalwholealreadyexecuted, no replay1894native. Expected30DECLAREDuntilactualreceipt; no fullphase/merge/productdeploy grant. OfflineUreviewd69c/assetsCHECK0/carrierc829 held; bootstrap/transport/window/RoleACK stillNOTperformed. WholeprematureGATE6e9e remainsUNQUALIFIED_PROCESS: actualaudit0495b4e6/14publicartifacts byteheld/tools7steps0/A+B143/countsUNKNOWN, exactlabelownDockerempty19:31:31, no globalcleanupclaim. No intermediatewholegate restart; finaltrain remainsrequired. WF evidenceIOrepair precedesnextlaunch, no lockoverride/mirrorclaim.'
snapshot=f'ANSWER {stamp} TO ROOT: PR171 f407/packet429e/reviewc327SOURCEclosed/defaultPG0: FIRSTFORMALWHOLE7affectedA TERMINAL1923PASS1approvedrouter-onlySI5skip/417.8s/CLEAN/all2487RAW+metadataheld/8cc807eb, receiptfullactual7/deltaFALSE/no diagnosticflag. Includesactualold81+new7 sentinels/publicpositives andcross-owner architecture/SI5c/router/serial/Rootcontrol/namespace; newfilterbeforePath isactualexecuted, sharednativepredicate held. Localc44671fact/privateexclusionUNQUALIFIED stayshistorical, neverrelabelednever-read orreplayed. NativeNEW7 controls nextavailableordinaryslot afterdeploy30/stackobserverpriority; finalcarrier/gates/review/merge stillOPEN, no intermediatefullgate.'
for repo, kind in [(R,'main'),(R/'.claude/worktrees/p6-test-deploy-manifest','deploy'),(R/'.claude/worktrees/p56-local-snapshot-filter','snapshot')]:
    p=repo/'docs/HANDOFF.md'
    s=p.read_text(encoding='utf-8')
    marker='## Now (current entries only)\n\n'
    assert s.count(marker)==1
    s=s.replace(marker,marker+(deploy+'\n\n' if kind in {'main','deploy'} else '')+(snapshot+'\n\n' if kind in {'main','snapshot'} else ''),1)
    rows=s.splitlines()
    if kind in {'main','deploy'}:
        prefix='| P6 governed SI9 test fixture deploy manifest |'
        ids=[i for i,v in enumerate(rows) if v.startswith(prefix)]
        assert len(ids)==1
        rows[ids[0]]=prefix+' Rootqualification / win-naji; DRAFTPR170 | Current6e9e/defaultPG0/SAMEreviewclosed/FIRSTformal4affectedA1894PASS1f150e8c/CLEAN. FirstnativeNEW30/10nodes releasedpendingWFIOrepair; expectedcasesdeclarednotmeasured. Originaldiagnosticfail+repairheld; discardedwholegateINFRA/processUNQUALIFIED/ownlabelretired0495. Qualifieddevfixturetooluse only/no productdeploy; finaltrain/gates/review/merge/actualbootstrap/transfer/RootACK stillOPEN. |'
    if kind in {'main','snapshot'}:
        prefix='| P5/P6 local snapshot protected-name refusal |'
        ids=[i for i,v in enumerate(rows) if v.startswith(prefix)]
        if len(ids)==1:
            rows[ids[0]]=prefix+' Rootqualification / E11Sourceheld / ReconCLOSED / win-naji; DRAFTPR171 | f407/429e/reviewc327/defaultPG0/FIRSTformal7affectedA1923PASS1approvednativeSI5skip/8cc807eb/CLEAN/all2487RAWmetadata. New7actualexecuted+old81/cross-ownerpaths; nativeNEW7pending, finaltrain/gates/review/merge OPEN. Localprivate-exclusionhistoricaldebt notrewritten. |'
    p.write_text('\n'.join(rows)+'\n',encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
for repo,branch in [(R/'.claude/worktrees/p6-test-deploy-manifest','codex/p6-test-deploy-manifest'),(R/'.claude/worktrees/p56-local-snapshot-filter','codex/p56-local-snapshot-filter'),(R,'main')]:
    for args in [['add','docs/HANDOFF.md'],['commit','-m','Record actual current affected leg and schedule bounded native controls'],['push','origin',branch]]:
        subprocess.run(g+args,cwd=repo,env=env,check=True)
