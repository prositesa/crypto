from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');cache=root/'.cache/continuation-20261024';h4=cache/'h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((h4/'acceptance/first956.json').read_bytes())=='6f3e01e221de5a999e1d969dc871c5ca76bd5a682a2272fab6f3d2e1c43094a1'
tree=root/'.claude/worktrees/codex-phase4-integration'
new=['tests/invariants/fakes/__init__.py','tests/invariants/fakes/fake_guard.py','tests/integration/risk/test_guard_independence.py']
assert all(not (tree/p).exists() for p in new)
claim={'status':'CLAIM_BEFORE_SOURCE_EDIT','owner':'Codex01a16a93 ROOT / kr4_review cache-proposal; win-naji; PR9','scope_new_paths':new,'shared_path_already_root_claimed':'src/trader_safebox/data/MANIFEST.toml','preimages':{p:None for p in new},'purpose':'P4AMD8 INDEP-02 named independent FakeGuard, exact SI plan SI6 namedfixture path, minimal pure independent SI1-only fixture and ordinary native P4 integration controls. Reuse originalownedfixtures/kernel/oracles; no productionSI6publisher/socket/writecode, no newpropertyfile or frozenbyte edit. Cache proposal must be reviewed before any source application.'}
p=cache/'phase4-guard-dependency/fake-guard-claim-before-code.json';assert not p.exists();p.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
block='''
- 2026-10-24, Codex01a16a93 / win-naji: FIRST956 BOUNDED H4 PROOFS CLOSED, SCOPE RECONCILED.
  first9566f3e01e2 adds R0-R8 ALL206origins/205actualtrials as203newdistinct+2neworiginal
  witnesses0extra. Raw187strict+18INFRA unchanged; exact root18qualificationb80dd60d and
  independent8cb81bf2 pin real call causes,2 enumvalue-dependent IDs, groupedAssertions,
  originalscanner AR-P04/BROKEN/RSK1 and canonicaljson2alias/all4actualnamedfailures.
  Prior165 andCTX4/root5exact callqualifications CLOSED11ba41e7/9fd73724; composite8 CLOSED
  9e5825a0, both16targets actually applied/imported/restored; allparent753/745/583 retained.
  Full1031original scopeoverlay6484966f resolves no unidentified row; explicitlyOPEN47
  prerequisite rows: MV0/MV1 thirteen inclM0-8 fourspellings, KR0 retained20, KR12 fourteen.
  MV01-12-CEF terminal10strict+2semantic, fullrestore; peerrawreview pending. Metadata-only
  scope-helper declaredkind concern being checked against ACTUAL savedimports, no rerun bydefault.
  Create-source narrowdriver independently read byROOT; wrongexistingpin actually refused
  beforegateimport/output/native cb2b3f40. Harmlesscreatecontrol terminalSURVIVED1expected,
  fullabsence/private/source restored, independentreviewpending;0H4credit, real4notyetreleased.
  OriginalSI1 authority48files restoredbyteexact to canonical.cache/si-impl/SI1 (4d492fc1).
  ExistingPR9REVIEWDRAFT17source paths applied after publishedclaim+sync, originalfrozen
  75f67054unchanged, realSI2KrakenE5b5 notstub,20manifestrows+4locks preserved,2ARMappends.
  Additive actualshippedKR1fee-cap integrationpin+11amendregressioncases; original121testASTs
  unchanged. Originalrulesfb0665still UNCHANGED, NO nativeRED yet. Independent source audit
  found conditional-entry AMEND routing/classification hole;3site cachefixproposed57a4bf97.
  Two further reviewed concerns(applicableKrakenIMtier andaccepted40digitroundingdirection)
  have test/repair proposals pending. DoNOTacceptsavedSI1/currentdraftorPhase4until actual
  regressionRED/repairGREEN/source review and finalgates; no futureSAFEBOX vendorapprovalclaimed.
  CLAIM EXTENSION before sourceedit: tests/invariants/fakes/{__init__,fake_guard}.py and
  tests/integration/risk/test_guard_independence.py; rootsharedMANIFESTalreadyowned.
  Exact preimagesNone in phase4-guard-dependency/fake-guard-claim-before-code.json; kr4cache-only
  proposal implementsnamed P4INDEP-02 via actualindependentkernel, not enginehelpers; futureSI6
  publisher/signing/deploy outofscope. ROOTsourcewriter only. No newproperty/frozenedit.
  NEXT finishremaining47scope/proof dispositions, SI1nativeRED+boundedrepairs/currentFakeGuard,
  thenH4gate/finalVtwice/ARM/thorough/scope/report/publicexits. mainusermerge, no router/LIVE.
'''
message=cache/'phase4-956-guard-message.txt';message.write_text('docs: preserve956 H4 proofs and claim remaining original guard independence\n',encoding='utf-8')
records=[]
for current,branch in [(root,'claude/project-status-remaining-dd262f'),(tree,'codex/phase4-integration')]:
    def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=current,text=True,encoding='utf-8').strip()
    assert git('branch','--show-current')==branch and not git('diff','--cached','--name-only')
    if current==root:assert not git('status','--porcelain=v1')
    p=current/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8')
    marker=next(x for x in text.splitlines() if x.startswith('## Now ('))+'\n'
    assert 'FIRST956 BOUNDED H4 PROOFS CLOSED' not in text
    text=text.replace(marker,marker+block,1)
    old=next(x for x in text.splitlines() if x.startswith('| P4 H4 final mutation campaign |'))
    text=text.replace(old,'| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | first956 CLOSED bounded proofs;1031originalscope indexed incl47explicitprereqs. MV01-12/createcontrol terminalreviewpending; KR020/KR1214 mapping. SI1originaldraftsourceaudit3findings/currentFakeGuard dependency; H4gate/finalV OPEN. No completed-proof replay. |',1)
    p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=current,check=True)
    assert git('diff','--cached','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=current,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=current,check=True)
    records.append({'branch':branch,'head':git('rev-parse','HEAD')})
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');text=memory.read_text(encoding='utf-8')
memory.write_text(text+'''\n\n2026-10-24 LATEST first9566f3e01e2 accepted bounded H4 proofs; allparents preserved.
R0205/206origins=187strict+18exactmanualb80dd60d; peer8cb81bf2;203new+2duplicatewitness0extra.
1031originalscope6484966f explicitly47prereqsMV01(13),KR0retained20,KR1214open, notsilentcomplete.
MV01-12terminal10strict+2semantic/allrestore, scope-helper declaredkind audit noautomaticreplay.
CreateharmlesscontrolterminalSURVIVED1expected0credit/fullrestore, peerpending; real4NOTlaunched.
SI1original48cacherestored4d492fc1; PR9reviewdraft17paths afterclaim+sync (notaccepted/committedyet).
Frozen75f67054exact, realSI2KrakenE5b5neverstub,manifestold20rows/4locks preserved,ARM2appended.
Feeconfigintegrationtest+11amendregressiontests added; originalrulesfb0665unchanged, nativeREDnotyet.
SourceauditfoundAMENDRIrouting/classificationhole57a4bf97; applicableKrakenIMtier and40digitrounding
concerns awaitingsealedtests/repair. DoNOTgreenSI1/Phase4fromold421/1110+1RED/nativecount956.
NamedFakeGuard3newpathsCLAIMEDbeforecode; kr4cacheproposal,ROOTonlysourcewrites. LaterSI6runtime
publisher/socket/deploy notpulledin. FutureSAFEBOXvendorapprovals notclaimed; mainusermerge.
NEXT finish47currentobligations+nativeguardregression/repairs/independence->H4gate/VtwiceARMthorough
scope/report/publicexits. No router/LIVE. P5WIP preserved/deferred. Continueuntilformalclose/publish.
''',encoding='utf-8',newline='\n')
(cache/'phase4-956-checkpoints.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
