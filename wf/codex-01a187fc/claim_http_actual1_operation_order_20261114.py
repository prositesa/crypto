from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-arabic-assets'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
H=B/'portal-http-runtime-next-v1';E=H/'arabic-http-actual1-operation-order-source2-claim-v1'
assert not E.exists()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def g(w,*a):return subprocess.check_output(['git','-C',str(w),*a]).decode('utf-8').strip()
assert not g(W,'status','--porcelain=v1')
proof=json.loads((H/'arabic-http-verifier-first-call-author-v1/f1/SOURCE_PROOF.json').read_text(encoding='utf-8'))
for n,s in proof['effective6'].items():assert sha(R/n)==s,n
for n,s in proof['fixed_product_inputs'].items():assert sha(W/n)==s,n
stamp=datetime.datetime.now(datetime.UTC).isoformat()
names=['src/trader_dash/app.py','tests/architecture/test_tripwires.py','AGENTS.md','docs/spec/mistakes-ledger.md']
claim={'at':stamp,'status':'BEFORE_ACTUAL_FIRST1_SOURCE2_OPERATION_ORDER_REPAIR','owner':'RootP6Codex01a1d35d-6f16 / original p6_http_source SOURCE2+docs2+ownHF after audit handback / win-naji',
'beforehead':g(W,'rev-parse','HEAD'),'before':{n:sha(W/n) for n in names},'effective6':proof['effective6'],
'actual_RED_FIRST1_sha256':'ec4d15c729eaefc8b32d3992df230a04c82554fec60c9f903e632405ceed52e2',
'diagnosis_sha256':'28692885717a2dd7bc9b542e4ae39f3e32aa4f69cbb485609305174588384512',
'diagnosis':'Five local Operation capsules capture future absent bindings: REQUEST_REFUSED->PUBLIC_REFUSED; REQUEST_FAILED->PUBLIC_FAILED; ADMIT->STATIC_METADATA; STATIC_CHECK->ASSET_CHECK; STATIC_SELECT->ASSET_SELECT. Actual first and secondary refusal trace match this original constructor capture behavior.',
'scope':[
'Reorder only same finite _Operation.of declarations in app so every consumed module binding exists before capture. Preserve every product function/class body, every capsule name/owner/member/value expression, original matcher/code/global/closure/metadata enforcement and all existing table censuses.',
'Add finite ARCH source/order graph positive and same-RAW forward-dependency mutants, compiled source CodeType/co_names preflight with no imports/exec. Prove original source/order after normalization and exact repair inverse; no new genericglobal exclusion or delayed runtime recapture/identity bypass.',
'Existing test_http_static payloads/decorators/IDs all103 byteheld, security9399/fullsource other3held, all assets/core/domain/device/grants/config/fixedfixtures held. Run actualfailed1 only first then uncollected/new/concretelyaffected after qualification; no remaining102 on known RED.',
'Append one exact same-fix AGENTS+mistakes-ledger lesson after beforepins/claim. No replacement rules/provider memory. HF Now+row+Arabicsummary same source/resultcommit/pushverify.',
'Configured AST/Ruff/format/strictMypy2 and wholebyte/AST inverses/censuses/frozenCP. No productimports/pytest/Docker/SSH/native/build. Root owns originalPG, runtimewindows, mainHF/sharedmemory/PR/gate integration.',
'Record actualRED0pass1fail/originalC0329 scope/status without relabeling. Whole90/wholegates/native/default/phase6OPEN.'
]}
E.mkdir();(E/'CLAIM.json').write_bytes((json.dumps(claim,indent=2)+'\n').encode('utf-8'));cs=sha(E/'CLAIM.json')
fact=('ACTUAL_HTTP_FIRST1_RED0PASS1FAIL_CLEANec4d_BEFORE_ORDER_SOURCE2_REPAIR'+cs[:8]+'. '
'Frozenf3da/2553 originalPGbf6fGREEN90/currentSOURCEdelta329boundedreviewheld; actualFIRST1DIAG-P6-ARABIC-HTTP-FIRST1-A failedbeforeassetlookup/sourceidentity, '
'pytest6.13s/step8.3 ROOTec4d15c729eaefc8b32d3992df230a04c82554fec60c9f903e632405ceed52e2 '
'atH/arabic-http-first1-runtime-preparation-v1/DIAG-P6-ARABIC-HTTP-FIRST1-A; original845/allRAWindexheld/no skip-deselect/labelABSENT8d5ab6/windowreturnedP5. '
'Sourcecompile-onlydiagnosis28692885 proves5forwardOperationcaptures, initialSTATIC_CHECK->ASSET_CHECK andsecondaryREQUEST_REFUSED->PUBLIC_REFUSEDactualtrace. '
'Rootclaim'+cs+' atH/arabic-http-actual1-operation-order-source2-claim-v1; originalauthorownsONLYappdeclarationreorder+finiteARCHgraph/control+samefixdocs2/ownHF; '
'allproductbodies/genericmatcher/other3source4/103payloads/assets/config/grantsheld/no exclusionsorrecapture. '
'NEXT source2/static/inverses/freeze/independentdelta/currentPG/actualfailed1 thenuncollected102+newARCH/affectedoldcontexts; '
'remaining102UNRUN/whole90/native/default/TLS/cohort/gates/main/release/full6OPEN. NoRootDockernativewindow.')
for w,branch in [(W,'codex/p6-portal-arabic-assets'),(R,'main')]:
 assert not g(w,'status','--porcelain=v1')
 hp=w/'docs/HANDOFF.md';raw=hp.read_bytes();ls=raw.decode('utf-8').splitlines()
 ids=[i for i,l in enumerate(ls) if l.startswith('ANSWER ') and 'PORTALARABIC_ASSETS CURRENT' in l];assert len(ids)==1
 ls[ids[0]]=f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT '+fact
 ids=[i for i,l in enumerate(ls) if l.startswith('| P6') and 'Draft199' in l];assert len(ids)==1
 prefix=ls[ids[0]].split('|')[1]
 ls[ids[0]]='|'+prefix+'| RootP6Codex01a1d35d-6f16 / p6_http_source orderSOURCE2+docs2 / win-naji; [Draft199](https://github.com/prositesa/crypto/pull/199) | ActualFIRST1 RED0P1F/CLEANec4d/label8d5a/windowreturned. Diagnosis2869 confirms5forwardcapsulebindings; BEFOREsource2claim'+cs[:8]+' appdeclarationorder+finiteARCHgraph/doc2; genericmatcher/bodies/103payloadsheld. NEXT source/static/delta/currentPG/failed1 thenremaining102+new/affected; whole90/native/default/full6OPEN. |'
 ids=[i for i,l in enumerate(ls) if l.startswith('- المرحلة٦ مفتوحة.')];assert len(ids)==1
 ls[ids[0]]='- المرحلة٦ مفتوحة. أول تشغيل فعلي للواجهة رفض تقديم الصفحة؛ ثبت أن خمسة سجلات هوية تُنشأ قبل تعريف القيم التي تراقبها. حُجز تصحيح ترتيبها وفحص معماري يمنع تكراره، مع بقاء فاحص الهوية وشروط المنتج. حالتا مخطط السوق ناجحتان؛ اتصال السوق وربط حقائق المخطط ومسار PAPER والقبول الشامل مستمرة.'
 if w==R:
  ids=[i for i,l in enumerate(ls) if l.startswith('ANSWER ') and 'PHASE6 FULL CLOSURE CURRENT' in l];assert len(ids)==1
  ls[ids[0]]+= ' HTTPactualFIRST1nowRED0P1F/CLEANec4d; orderdiagnosis2869/BEFORErepairclaim'+cs[:8]+' supersedesFIRST1prepared-onlystatus; no102run/P5windowreturned. SSE6efe/CPeb3c/staticPASS/134source-qualifiedUNRUN nowRootnonauthorreview/currentPGnext. NativeStage1OPEN2precontentrace+trusteddenysetomissionunderownerfix/no runtime.'
 new=('\n'.join(ls)+'\n').encode('utf-8');assert hp.read_bytes()==raw;(E/(w.name+'_BEFORE_HANDOFF.md')).write_bytes(raw);hp.write_bytes(new)
 for args in [['add','--','docs/HANDOFF.md'],['diff','--cached','--check'],['commit','-m','Record actual HTTP refusal and claim finite capture order repair'],['push','origin','HEAD:'+branch]]:subprocess.run(['git','-C',str(w),*args],check=True)
 head=g(w,'rev-parse','HEAD');assert g(w,'ls-remote','origin','refs/heads/'+branch).split()[0]==head
 print(branch,head,cs,flush=True)
