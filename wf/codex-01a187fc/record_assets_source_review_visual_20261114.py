"""Record the bounded original-source review and actual static browser observations."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib, json, subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-portal-arabic-assets'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'early-arabic-assets-visual-qa-v1'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def run(w,*args):
 return subprocess.run(args,cwd=w,check=True,capture_output=True,encoding='utf-8').stdout.strip()
assert run(W,'git','rev-parse','HEAD')=='ed40b355f68e6dbd86b16f9f6e8aed76d2ab042b'
assert not run(W,'git','status','--porcelain')
review=H/'integrated-review-v1/ARABIC_ASSETS6_JS_REPAIR_DELTA_REVIEW.json'
joined=H/'integrated-review-v1/ARABIC_ASSETS6_SOURCE_JOINED_QUALIFIER.json'
assert sha(review)=='bc489e391b8e7716cb00bde8a41f581ffe0f5eaa8165b9858d6739af7d605fd9'
assert sha(joined)=='3d43448fdd0ba3a1187fa2bfafcc1e3b27327ee9bc70823adb2aa460a3d23fa0'
assert json.loads(review.read_text(encoding='utf-8'))['open_findings']==0
session=json.loads((E/'SESSION.json').read_text(encoding='utf-8'))
assert session['source_head']==run(W,'git','rev-parse','HEAD')
assert json.loads((E/'CLOSED.json').read_text(encoding='utf-8'))['closed']
now=datetime.now(UTC).isoformat()
record={'at':now,'source_head':session['source_head'],'status':'BOUNDED_STATIC_BROWSER_PREVIEW_COMPLETE_NOT_BACKEND_ACCEPTANCE','source_review':{'status':'CLOSED0_SOURCE_ONLY','delta_sha256':sha(review),'joined_sha256':sha(joined),'original_OPEN2_preserved':True},'observations':{'desktop_dom_viewport':[1280,720],'mobile_dom_viewport':[390,844],'direction':'rtl','horizontal_overflow_at_both_viewports':False,'body_font':'Portal Arabic Sans, system-ui, sans-serif','font_faces_size':1,'document_fonts_check_Arabic':True,'mobile_sidebar_collapse_expand':'observed actual expanded/collapsed state','theme_toggle':'actual dark then restored light','unavailable_api':'visible truthful unavailable/unknown facts; disabled account mutations; no cached result/fake zero/READY','console_error_warn_observed':[]},'screenshots':{p.name:{'sha256':sha(p),'bytes':p.stat().st_size,'format':'JPEG'} for p in E.glob('*.jpg')},'limitations':['Static localhost development helper with only fixed first-party assets; all API requests return empty503. No product Python import/backend/account/credential/native effect.','Desktop screenshot output covers only part of the DOM viewport; fullPage screenshot API failed. Mobile screenshots show actual narrow/collapsed layout. No full visual parity/contrast/keyboard certification.','Initial screenshot files used .png suffix although returned bytes were JPEG; filenames corrected without changing bytes. Optional Pillow metadata import unavailable, no installation.','AX theme button exposed as checkbox, DOM actual role button; failed checkbox locator made no change and was corrected from fresh DOM.','No original HTTP/static loader/package/TLS/fingerprint/Core/ASGI/source origin/default/native/phase acceptance.'],'cleanup':{'browser_tab_closed':True,'viewport_override_reset':True,'preview_server_closed':True,'closed_receipt_sha256':sha(E/'CLOSED.json')},'next':'Qualify198; ordinary development dependency integration into SAME199 then exact serving/package/policy/lifecycle/test lease before source changes.'}
p=E/'RESULT.json';assert not p.exists();p.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n');pin=sha(p)
current=f'ANSWER {now} TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT publisheded40b355/source6/Tdd569be/all2549. Independent JS delta review CLOSED0_SOURCE_ONLY bc489e39 +joined3d43448f after actualCURRENT|APPLIED/native-string/AccountId ABI repair; initialOPEN2a7e363 retained. Original47 isolated JS DATA controls/staticb016/proofad73, other4assets/11helpers fixed. Actual static browser preview {pin} atH/early-arabic-assets-visual-qa-v1: RTL1280/390 nohorizontaloverflow, localfontchecktrue, actualmobilecollapse/theme/restored; JPEGscreenshots saved, desktopcapturepartial/fullPageAPIunavailable. NO originalbackend/HTTP/auth/package/TLS/native/phase acceptance; helper returnedonly503API and closed, tabclosed/viewportreset. Source6 HOLD/cleanRootcustody; SAMEgoal UNHOOKED. NEXT qualify198 thenordinarydevelopmentdependency integration and exact serving/package/policy/bounds/lifecycle/test beforeeditclaim. Full6OPEN.'
row='| P6 early local Arabic portal assets | RootCodex01a1d35d-6f16 / source6 HOLD, serving integration preflight / win-naji; [Draft199](https://github.com/prositesa/crypto/pull/199) | Publisheded40/source6/2549; independent source CLOSED0 bc489+3d434; static browser RTL/font/mobile/theme observed with truthful503, receipt'+pin[:12]+'. UNHOOKED original HTTP/package/native; NEXT qualified198 dependency thenexact serving/source/test claim. Full6OPEN. |'
summary='- المرحلة٦ مفتوحة. نجح فحص إصلاح التعطيل في٣٥ حالة والتوافق في١٤ حالة. أُغلقت ملاحظات مصدر الواجهة، وظهرت العربية والخط والقائمة على عرض الجوال؛ هذا فحص ملفات فقط، وربطها بالخدمة باقٍ. إصلاح مصدر الصحة قيد الإكمال قبل اختباراته الفعلية. مسارPAPER الكامل والتشغيل الأصلي والقبول الشامل باقية.'
def update(w,is_main,task_head=None):
 assert not run(w,'git','status','--porcelain')
 head=run(w,'git','rev-parse','HEAD');p=w/'docs/HANDOFF.md';raw=p.read_bytes();nl='\r\n' if b'\r\n' in raw else '\n';lines=raw.decode('utf-8').splitlines(keepends=True)
 now_indices=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'PORTALARABIC_ASSETS ' in s];assert len(now_indices)==1
 lines[now_indices[0]]=current+(f' TaskHFcarrier{task_head} remoteverified.' if task_head else '')+nl
 rows=[i for i,s in enumerate(lines) if s.startswith('| P6 early local Arabic portal assets |')];assert len(rows)==1;lines[rows[0]]=row+nl
 targets=[i for i,s in enumerate(lines[:100]) if s.startswith('- المرحلة٦ مفتوحة. نجحت إصلاحات التعطيل')];assert len(targets)==1;lines[targets[0]]=summary+nl
 lines=[s for s in lines if not s.startswith('- المرحلة٦ مفتوحة. اجتاز نطاق سجل نتيجة المزوّد٧٦٧٥')]
 assert p.read_bytes()==raw and run(w,'git','rev-parse','HEAD')==head
 p.write_bytes(''.join(lines).encode('utf-8'));run(w,'git','diff','--check','--','docs/HANDOFF.md');run(w,'git','add','--','docs/HANDOFF.md');assert run(w,'git','diff','--cached','--name-only')=='docs/HANDOFF.md'
 run(w,'git','commit','-m','docs: record Arabic source review and bounded browser evidence');branch=run(w,'git','branch','--show-current');run(w,'git','push','origin',branch);head=run(w,'git','rev-parse','HEAD');assert run(w,'git','ls-remote','origin','refs/heads/'+branch).split()[0]==head
 return head
task=update(W,False);main=update(R,True,task)
(E/'PUBLISHED.json').write_text(json.dumps({'result_sha256':pin,'task_hf_carrier':task,'main_pointer':main,'remote_verified':True},indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'result_sha256':pin,'task_hf_carrier':task,'main_pointer':main}))
