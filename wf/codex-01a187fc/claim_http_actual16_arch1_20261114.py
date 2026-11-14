from pathlib import Path
import json,datetime,hashlib,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-arabic-assets'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'arabic-http-actual16-architecture1-claim-v1';assert not E.exists()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def g(w,*a):return subprocess.check_output(['git','-C',str(w),*a]).decode('utf-8').strip()
assert not g(W,'status','--porcelain=v1')
cp=json.loads((H/'arabic-http-actual1-operation-order-source2-author-v1/f1/CHECKPOINT.json').read_text(encoding='utf-8'))
for group in ['source2','held_source2','fixed_product_inputs','fixed_existing_fixtures']:
 for n,d in cp[group].items():assert sha(W/n)==d,n
for n,d in cp['effective6'].items():assert sha(R/n)==d,n
stamp=datetime.datetime.now(datetime.UTC).isoformat()
names=['tests/architecture/test_tripwires.py','AGENTS.md','docs/spec/mistakes-ledger.md']
claim={'at':stamp,'status':'BEFORE_ARCHITECTURE1_DOCS2_REPAIR_ACTUAL_FAILED16','owner':'RootP6Codex01a1d35d-6f16 acting ARCH1+docs2+ownHF / win-naji',
'beforehead':g(W,'rev-parse','HEAD'),'before':{n:sha(W/n) for n in names},'effective6':cp['effective6'],
'actual_source_head':cp['source_head'],'actual_remaining108_RED_sha256':'7b78980522e6002911ce500d0e81de89eb84cee454af02a0d6a6463a3fe436de',
'actual_outcomes':'92PASS16FAIL/CLEAN; all16architecture; no product/unitcase failure','diagnosis_sha256':'fc4b03a0592e7f6f0bb1b090579a384f99635945e8db93af8166d8c898f06a28',
'scope':[
'Only owned static-family test_tripwires callers: select exact _Input.of @classmethod and PortalSecurity.static @contextmanager with a finite two-context selector. Generic _portal_core_function no-decorator rule stays exact and every other caller unchanged.',
'Bind owned static app/security source tests to existing exact subject grant identities: APPimports + DISABLEappPOST for app, HTTPpolicysecurityPOST for security. No changes to scope_portal.py, scanner, existing grant rows, permission counts, registry or production. Preserve all sameRAW/mutant/refusal assertions.',
'Add causal finite decorator/source-subject controls and prove old test payloads/IDs/limits unchanged outside necessary selector/table arguments. Original six affected function contexts may require exact failed and changed-context qualification; do not replay unaffected92 or first1 without a concrete changed input.',
'Append exact same-fix lesson in existing AGENTS+mistakes-ledger; ownHF Now/row/Arabic in same repair/result commit. Actual RED and first1PASS6e0e remain source-specific.',
'Preserve all product sources including app5e0c/security9399/unit04bb/assets/domain/config/device/Core/old tables and generic helpers. AST/byte inverse, configured static1, selector/reservedrequest preflight, frozen source checkpoint before meaningful focused runtime by Root.',
'No product/test module imports or pytest on Windows, no Docker/SSH/native/build/router/LIVE. Independent delta debt carried to integrated review; whole90/native/default/cohort/phase6 OPEN.'
]}
E.mkdir();(E/'CLAIM.json').write_bytes((json.dumps(claim,indent=2)+'\n').encode('utf-8'));cs=sha(E/'CLAIM.json')
for w,branch in [(W,'codex/p6-portal-arabic-assets'),(R,'main')]:
 assert not g(w,'status','--porcelain=v1');hp=w/'docs/HANDOFF.md';raw=hp.read_bytes();ls=raw.decode('utf-8').splitlines()
 ids=[i for i,l in enumerate(ls) if l.startswith('ANSWER ') and 'PORTALARABIC_ASSETS CURRENT' in l];assert len(ids)==1
 ls[ids[0]]=(f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT ACTUAL_REMAINING108_RED92PASS16FAIL_CLEAN7b78_BEFORE_ARCH1_REPAIR'+cs[:8]+'. '
 'Source54165/2553/currentPG0816GREEN90/SOURCEC02edf/first1PASS6e0eheld. Original845DIAG-P6-ARABIC-HTTP-REMAINING108-A actual92P16F/CLEAN/step56.6 ROOT7b78980522e6002911ce500d0e81de89eb84cee454af02a0d6a6463a3fe436de atH/arabic-http-order-source2-remaining108-runtime-preparation-v1/DIAG-P6-ARABIC-HTTP-REMAINING108-A; allRAWindexheld/no skip-deselect/ownedlabelc263/windowreturnedP5. '
 'All16ARCH: 7strictplainselectorwrongforInput.ofclassmethod,1sameforsecurity.staticcontextmanager,8newtestsusedpolicyHTTPtableinsteadofexistingAPP+DISABLEidentityrows. Diagnosisfc4b03a0 confirmsNOnewgrant/productchangeneeded, supersedespreliminaryscope-predicateguess. '
 'Rootclaim'+cs+' atH/arabic-http-actual16-architecture1-claim-v1/CLAIM.json; actingRootownsONLYARCH1+samefixdocs2+ownHF, finiteexactselectorandexisting-subject-tablecompanion; generichelper/scanner/rules/grants/allproduct/unitpayloadsheld. '
 'NEXT exactsource/static/inverses/independentdelta/currentPG/failed+new+concretelyaffectedcontexts; passing92andfirst1notblanketreplayed/no109GREEN. Native/default/whole90gates/batch/main/release/full6OPEN.')
 ids=[i for i,l in enumerate(ls) if l.startswith('| P6') and 'Draft199' in l];assert len(ids)==1;prefix=ls[ids[0]].split('|')[1]
 ls[ids[0]]='|'+prefix+'| RootP6Codex01a1d35d-6f16 actingARCH1+docs2 / win-naji; [Draft199](https://github.com/prositesa/crypto/pull/199) | Actual108RED92P16F/CLEAN7b78/labelc263; all16ARCH diagnosedfc4b (strictdecoratorselectors8/wrongexistingtable8). BEFOREclaim'+cs[:8]+' finiteARCHonly; allproduct/unit/genericrules/grantsheld. First1PASS6e0e retained; NEXT source/static/qual/currentPG/failed-affectedonly/full6OPEN. |'
 ids=[i for i,l in enumerate(ls) if l.startswith('- المرحلة٦ مفتوحة.')];assert len(ids)==1
 ls[ids[0]]='- المرحلة٦ مفتوحة. فحص الواجهة المتبقي انتهى إلى٩٢ نجاحًا و١٦ إخفاقًا في فحوص المعمارية؛ السبب استعمال محدد دوال غير مناسب وجدول استثناءات مختلف داخل الاختبارات نفسها. حُجز التصحيح دون تعديل المنتج أو تخفيف الفاحص. نجاح الحالة الأولى و١٣٤ حالة السوق محفوظ؛ PAPER والقبول الكامل باقيان.'
 new=('\n'.join(ls)+'\n').encode('utf-8');assert hp.read_bytes()==raw;(E/(w.name+'_BEFORE_HANDOFF.md')).write_bytes(raw);hp.write_bytes(new)
 for a in [['add','--','docs/HANDOFF.md'],['diff','--cached','--check'],['commit','-m','Record actual HTTP architecture failures and claim finite test repair'],['push','origin','HEAD:'+branch]]:subprocess.run(['git','-C',str(w),*a],check=True)
 head=g(w,'rev-parse','HEAD');assert g(w,'ls-remote','origin','refs/heads/'+branch).split()[0]==head;print(branch,head,cs,flush=True)
