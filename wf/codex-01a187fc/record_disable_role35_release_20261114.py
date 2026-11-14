"""Record source repair and original current pre-gate before bounded runtime."""
import hashlib
import json
import subprocess
from datetime import UTC,datetime
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-disable'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'actual142-role-fix35-qualified-preparation-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for path,pin in [('actual142-role-fix-current-pregate-v1/RESULT.json','af943dd87a40bddc21b0a720edcf9ac9b1e94601894e88449c62a3ca9306edbf'),('integrated-review-v1/DISABLE_ROLE_FIX_SOURCE_REVIEW.json','7bb175b8291b34f4bfd751022e5734c2ff265ff40ce2e80a0e315220f590c857'),('actual142-role-fix35-qualified-preparation-v1/QUALIFICATION.json','30afde4ef198ae2d2a52addf9fc0dbc83383a0e5e142a7db95e587ff3729cb75')]:assert sha(H/path)==pin,path
pg=json.loads((H/'actual142-role-fix-current-pregate-v1/RESULT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact'] and len(pg['actual_affected_paths'])==67
now=datetime.now(UTC).isoformat()
value=f'ANSWER {now} TO ROOT / CODEX-P5: PORTALDISABLE7 CURRENT ROLE_FIX SOURCE76b402f337cf817862e79abdcbcd07553e9d9739/T27d898c4869b57b2447f39c2b1e1350110264fed/all2543. Beforeedit claim72f639 and authorCPc09c2314 source1 c40ab366/staticPASS99f822/proofee3f8d/inverse5e2d; all old test bodies and other8 source files held. Independent delta review CLOSED0_SOURCE_ONLY7bb175b8; repeated safety checks bound to exact preauthority/predecode/insidewrite/postcleanup roles, awaited cleanup ordering and original total4 preserved, new6 healthy-first same-raw causal mutants. Original default currentPG GREEN67/af943dd8 with all2543 RAW/index before-after exact and unchanged3da9 tool. Root AST qualification30afde4e/selectors85b6e958: exact5fn35cases failed2+new6+changed-predicate old19Core+8disable; these old27 legitimately depend on changed helper, original business140/currentFIRST3 excluded. Root releases ONLY diagnostic LinuxA DIAG-P6-DISABLE-ROLE35-A through unchanged845/generic4ce; stop on RED/collection/identity, no source fix before measured claim. Original142 RED140PASS2FAIL/CLEANd272 on40c and separate FIRST3PASS75a remain historical actual source results, no synthetic wholeGREEN. Source9 HOLD and Root owns taskGit/HF; native/default/other early consumers/whole gates/integrated phase review/verified main merges/release/deploy/full6 OPEN. Real accounts BLOCKED until P7P8 acceptance STEP; P5 Root app/IMAGE/router window preserved. Original sync19286 LOCK_HELD1/no break/no full mirror credit.'
row='| P6 paired provider disable consumer | RootCodex01a1d35d-6f16 / original bounded Linux35 diagnostic / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | Current76b/2543/source1CPc09/static99f/inverse5e2/other8 held; independent sourceC0 7bb, originalcurrentPG67 GREENaf943. AST5fn35cases qualified30af: failed2+new6+old27 directly affected; original140/FIRST3 excluded. NEXT only LinuxA35 then exact result; no native/whole-gate/full6 acceptance. |'
summary='- المرحلة٦ مفتوحة. اكتمل إصلاح حارس ترتيب التحقق، واجتاز المراجعة المصدرية والفحص السابق للتشغيل على نسخته الحالية. التالي تشغيل الإخفاقين والضوابط الجديدة والمتأثرة فقط. إصلاح تجهيزات التوافق مستمر؛ مسار إقلاع ثم أمرPAPER وحفظ وإعادة تشغيل واستعادة وبقية القبول الأصلي باقٍ.'
def run(w,*args):return subprocess.run(args,cwd=w,capture_output=True,encoding='utf-8',check=True).stdout.strip()
assert run(W,'git','rev-parse','HEAD')=='76b402f337cf817862e79abdcbcd07553e9d9739'
records=[]
for w,branch in [(W,'codex/p6-portal-disable'),(R,'main')]:
 assert not run(w,'git','diff','--cached','--name-only')
 head=run(w,'git','rev-parse','HEAD');p=w/'docs/HANDOFF.md';before=p.read_bytes();nl='\r\n' if b'\r\n' in before else '\n';lines=before.decode('utf-8').splitlines(keepends=True)
 def replace(pred,text):
  found=[i for i,s in enumerate(lines) if pred(s)];assert len(found)==1,found;lines[found[0]]=text+nl
 replace(lambda s:s.startswith('ANSWER ') and 'PORTALDISABLE7 ' in s,value)
 replace(lambda s:s.startswith('| P6 paired provider disable consumer |'),row)
 replace(lambda s:s.startswith('- المرحلة٦ مفتوحة. نجح إصلاح توقع رسالة VERSION') or s.startswith('- المرحلة٦ مفتوحة. حُددت أسباب إخفاقات التوافق١١'),summary)
 if w==R:
  for i,s in enumerate(lines):
   if s.startswith('ANSWER ') and 'PHASE6 FULL CLOSURE CURRENT OPEN;' in s:
    lines[i]=s.replace('Current197 source40c: source9C0/PG67/FIRST3PASS then actual142 RED140P2F/CLEANd272, exact architecture repair source1+AGENTS claim; product fixed.','Current197 source76b: source1 repairCPc09/other8 held/sourceC0 7bb/originalcurrentPG67 GREENaf943; diagnostic35 failed2+new6+affected27 released only, original142REDd272 retained; product fixed.')
 assert run(w,'git','rev-parse','HEAD')==head and p.read_bytes()==before
 p.write_bytes(''.join(lines).encode('utf-8'));run(w,'git','diff','--check','--','docs/HANDOFF.md');run(w,'git','add','--','docs/HANDOFF.md');assert run(w,'git','diff','--cached','--name-only')=='docs/HANDOFF.md'
 run(w,'git','commit','-m','docs: record disable role repair review and current pre-gate');run(w,'git','push','origin',branch);h=run(w,'git','rev-parse','HEAD');assert run(w,'git','ls-remote','origin','refs/heads/'+branch).split()[0]==h;records.append({'branch':branch,'head':h,'remote_verified':True})
p=E/'RELEASED_CLAIMS.json';assert not p.exists();p.write_text(json.dumps({'at':now,'source':pg['head'],'pregate_sha256':sha(H/'actual142-role-fix-current-pregate-v1/RESULT.json'),'records':records,'release':'ONLY_ORIGINAL_DIAGNOSTIC_LINUX_A35','phase6':'OPEN'},indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps({'records':records}))
