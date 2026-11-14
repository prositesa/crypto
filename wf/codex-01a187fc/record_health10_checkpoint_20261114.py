"""Publish an actual bounded health checkpoint; never infer whole phase acceptance."""
from pathlib import Path
from datetime import UTC,datetime
import hashlib,json,subprocess,sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
assert len(sys.argv)==3
stage,relative=sys.argv[1:];assert stage in {'pregate','first2','remaining65','affected'}
p=R/relative;assert p.is_relative_to(H) and p.is_file()
d=json.loads(p.read_text(encoding='utf-8'));sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert d['head']=='9d15801f467a0a412b4c9cbc2e61e6728f39bdcb' and d['included_RAW_and_all_metadata_before_after_exact']
cp=H/'public-healthz-author-v1/callback-origin-repair-v1/checkpoint-001-final-source10/CHECKPOINT.json'
assert sha(cp)=='c43acb1b3e2a5a38ce6d1e5ff4b22915652191dcf877cdf46e04345062f2a370'
for name,pin in json.loads(cp.read_text(encoding='utf-8'))['source10'].items():assert sha(W/name)==pin
pin=sha(p);now=datetime.now(UTC).isoformat()
if stage=='pregate':
 assert d['exit']==0 and d['git_metadata_count']==2544 and d['tool_sha256']=='3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
 result=f'current original full-default PG GREEN0 {pin} all2544raw/indexexact, actualaffected{len(d["actual_affected_paths"])}; no base/affected/grant override'
 next_step='Root FIRST2 GETHEAD originalLinuxA diagnostic onfrozen9d; qualificationa665d5f1. Other65/affectedUNRUN; product-only independent source review running, Root tests reviewed.'
else:
 assert d['scope']=='DIAGNOSTIC_NOT_QUALIFYING' and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
 result=f'actual original LinuxA {stage} outcomes{json.dumps(d["outcomes"],separators=(",",":"))}/exit{d["exit"]}/CLEAN {pin}; no skip/deselect credit beyond actualreceipt'
 next_step=('Preserve measuredRED, fix exactcause under existingowner before dependent scopes.' if d['exit'] else 'Continue only unrun/new/failed/concretelyaffected scopes on samefrozen source; original whole RED retained. Serving199 dependency remains pending originalhealth qualification.')
finding=(' Independentproductionreview OPEN1 HEALTH05 db74a53c atH/integrated-review-v1/HEALTH198_PRODUCTION_SOURCE10_REVIEW_OPEN1.json: actualpostyield _health_current dynamicself._check andoriginalrefusalpath needfinite declaringorigin check beforedispatch; Root sourceconfirmed, no donor/runtimefailureyet. No dependentmerge/fullgate; remaining197 diagnostic onfrozen9d retainedforunrun scopes, thenboundedrepair andonlynew/affected controls.' if stage!='pregate' else '')
current=f'ANSWER {now} TO ROOT / CODEX-P5: PORTALHEALTHZ10 CURRENT frozen9d15801f/T30177717/all2544 source10 CPc43acb1b/static2f92, originalcanonicalprefix+exactonewireimportinverse/original60held+new7. {result}. Evidence {relative}. NEXT {next_step}{finding} No native1001/1002/default/wholegate/merge/release/phase acceptance; full6OPEN, realaccountsBLOCKED7/8acceptanceSTEP.'
row=f'| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / source10 HOLD/runtime qualification / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | Frozen9d15801f/2544/staticPASS; {result}. NEXT {next_step}{finding} Full6OPEN. |'
summary='- المرحلة٦ مفتوحة. نجح إصلاح التعطيل في٣٥ حالة والتوافق في١٤ حالة، وأُغلقت ملاحظات مصدر الواجهة وظهرت العربية على عرض الجوال. '+('اجتاز مصدر فحص الصحة الفحص الثابت؛ حالتاGET وHEAD الفعليتان هما التاليتان.' if stage=='pregate' else ('نجح التشغيل الفعلي لـGET وHEAD عبرCore؛ بقية الحالات الجديدة والمتأثرة تالية.' if stage=='first2' and d['exit']==0 else ('حُفظت نتيجة فحص الصحة الفعلية وإخفاقاتها؛ يُعالج السبب المحدد قبل متابعة ما يعتمد عليه.' if d['exit'] else 'نجح النطاق المحدد لفحص الصحة؛ تأهيل الحالات المتأثرة وربط الواجهة باقيان.')))+' مسارPAPER الكامل والتشغيل الأصلي والقبول الشامل باقية.'
def run(w,*a):return subprocess.run(a,cwd=w,check=True,capture_output=True,encoding='utf-8').stdout.strip()
def publish(w,task=None):
 assert not run(w,'git','status','--porcelain')
 head=run(w,'git','rev-parse','HEAD');hf=w/'docs/HANDOFF.md';raw=hf.read_bytes();nl='\r\n' if b'\r\n' in raw else '\n';lines=raw.decode('utf-8').splitlines(keepends=True)
 indices=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'PORTALHEALTHZ10 ' in s];assert len(indices)==1;lines[indices[0]]=current+(f' TaskHFcarrier{task} verified.' if task else '')+nl
 indices=[i for i,s in enumerate(lines) if s.startswith('| P6 original Core public healthz consumer |')];assert len(indices)==1;lines[indices[0]]=row+nl
 indices=[i for i,s in enumerate(lines[:100]) if s.startswith('- المرحلة٦ مفتوحة. ') and ('التعطيل' in s or 'فحص الصحة' in s)];assert len(indices)==1;lines[indices[0]]=summary+nl
 if w==R:
  requests=[i for i,s in enumerate(lines) if s.startswith('REQUEST ') and 'NATIVE_RELEASE_ORIGINAL_PRODUCERS_FOR_P6.' in s];assert len(requests)==1
  if 'CODEX_P5_COORDINATION_DELIVERY' not in lines[requests[0]]:
   lines[requests[0]]=lines[requests[0]].rstrip('\r\n')+' ActualexistingP5thread active01a1d35d-362d identifiedbylist_threads andsameauthorisedrequest deliveredbysend_message_to_thread isError=false; B/native-release-producer-dependency-v1/CODEX_P5_COORDINATION_DELIVERY.json fd6efb856dbe007df68b4473066ad46f7bc71531b3daea62f8a8c70f41c3133d. No newtask/model/settings/ownershipchange; replypending.'+nl
  ids=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'PHASE6 FULL CLOSURE CURRENT OPEN;' in s];assert len(ids)==1
  lines[ids[0]]=f'ANSWER {now} TO ROOT / CODEX-P5: PHASE6 FULL CLOSURE CURRENT OPEN; RootCodex01a1d35d-6f16/win-naji. Full protectedPAPER startup->oneorder->save->restart->recovery unproved underP5Root01a1d35d-362d activeappIMAGE/routerwindow. Bounded19735PASSc5a1/19614PASS3d62 unchanged; current198 source9d checkpoint {stage} {pin}, exactrowabove. Arabic199 sourceed40 sourceC0bc489+3d434 andboundedstaticbrowser4c3c8e04 documented, originalHTTP/package unhooked. Effectiveexit/owner ebfaedd2 stillrequires genuineB12/P9/sharednativeharness/directCodex, L12health/SSE/localArabic/account/settings/signin, native8IMAGE/SI9/cohort/default/TLS/errorredaction, currentwholex86/native/container/mutations/independentbatchreview/verifiedmainmerges/release/deploy/HF-memorymirror. OriginalwholeREDs retained, no component-to-phase upgrade; realaccounts/signins/Kimi/canaries blocked7/8acceptanceSTEP. Nativeoriginalproducer request2a6856 remainswithP5owner/no preemption. Existingmemory4e2b11 andoriginalsyncpartial/lockmirror debt remain explicit.'+nl
  ids=[i for i,s in enumerate(lines) if s.startswith('| Phase 6 full closure (then 7, then 8) |')];assert len(ids)==1
  lines[ids[0]]=f'| Phase 6 full closure (then 7, then 8) | RootCodex01a1d35d-6f16 / win-naji; P5 separate01a1d35d-362d | OPEN. PAPERfullpath unproved. Bounded19735PASS/19614PASS; health198source9d {stage} checkpoint{pin[:12]}; Arabic199 sourceC0/staticbrowseronly/unhooked. GenuineB12/L12SSE/nativeIMAGE-SI9/cohort/default/TLS/wholegates/mutations/phasebatch/verifiedmerges/release-deploy/currentHF-memory remain; originalwholeRED preserved/accounttiming7/8acceptSTEP. Nativeproducerrequest withactiveP5owner. |'+nl
 lines=[s for s in lines if not s.startswith('- المرحلة٦ مفتوحة. اجتاز نطاق سجل نتيجة المزوّد٧٦٧٥')]
 assert hf.read_bytes()==raw and run(w,'git','rev-parse','HEAD')==head
 hf.write_bytes(''.join(lines).encode('utf-8'));run(w,'git','diff','--check','--','docs/HANDOFF.md');run(w,'git','add','--','docs/HANDOFF.md');assert run(w,'git','diff','--cached','--name-only')=='docs/HANDOFF.md';run(w,'git','commit','-m','docs: record actual health '+stage+' checkpoint');branch=run(w,'git','branch','--show-current');run(w,'git','push','origin',branch);head=run(w,'git','rev-parse','HEAD');assert run(w,'git','ls-remote','origin','refs/heads/'+branch).split()[0]==head;return head
task=publish(W);main=publish(R,task)
out=p.parent/('HF_RECORD_'+stage+'.json');assert not out.exists();out.write_text(json.dumps({'at':now,'source_result_sha256':pin,'task_hf_carrier':task,'main_pointer':main,'remote_verified':True},indent=2)+'\n',encoding='utf-8',newline='\n');print(out.read_text(encoding='utf-8'))
