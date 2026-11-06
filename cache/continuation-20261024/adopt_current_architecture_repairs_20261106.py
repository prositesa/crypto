from pathlib import Path
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'current-architecture-repair-20261106';S=T/'native-peer-import-grant-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def g(*a):return subprocess.check_output(['git',*a],cwd=W,encoding='utf-8').strip()
assert sha(T/'SOURCE_READY_SQL6.json')=='ed3165377c04aca726f0ffc9dbdd40cbf957b95c7b6c10c2fc5b4c61c453b07e'
assert sha(T/'INDEPENDENT_CRITICAL_REVIEW_PARENT_SQL6.json')=='e6882636e068638dfc29684d39f81f5d017c5ec89198fcd41bc94950e482eb10'
sql=json.loads((T/'SOURCE_READY_SQL6.json').read_text(encoding='utf-8'));scope=json.loads((S/'SOURCE_READY.json').read_text(encoding='utf-8'))
assert g('rev-parse','HEAD')=='f32470978c839e2dc3ec0c548294e58fe0cbd9ea' and not g('status','--porcelain')
files={}
for n,h in sql['files'].items():
 assert sha(W/n)==sql['originals'][n] and sha(T/'files'/n)==h,n
 files[n]=T/'files'/n
n=scope['file'];assert sha(W/n)==scope['original_sha256'] and sha(S/'files'/n)==scope['candidate_sha256']
files[n]=S/'files'/n;assert len(files)==7
doc=W/'docs/HANDOFF.md';original=doc.read_bytes();ls=original.decode('utf-8').splitlines()
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
 i=next(i for i,x in enumerate(ls) if x.startswith(prefix))
 ls[i]+=(' AFTERactualf32487P2F520952/Rootclaim99d567 +SQL6sourceIR e688 CLOSED0, adopt exact7source: sixSQLboundary ed316+ScopeBrain615515 oneimports-socket row only. '
  'Store.startup_refusals normalizesONLYSQLnativeError tosafeStoreRefusal.OPEN_FAILED; actualprepare/open/provision/close guarded, no CoreSQLalias/ruleexemption/broadcatch/budget/generalWriter/DbJournal change; oldwholeasserts/runtime methods held. '
  'NativeCoreownerUID check9bfa unchanged; newrow actualAST1→0 plus4negativeASTprobesrefused, allothergrants/PINNED/packages/functions exact. '
  'HoststaticsGREEN, sourceWIPnotready; nativefailed2+actuallychanged3WHOLEmodules+changedgrant2checks NEXT; no87replay/wholephaseacceptance. '
  'Metadata packets remaincache-only, Rootba7f criticalprefix/claim findings undernewv2 review; UIDd2dd crossboot sourceguard issue Root922c confirmed; no unreviewedmetadata adoption.')
i=ls.index('## ملخص للمستخدم (Arabic summary for the user)');ls[i+2:i+2]=[
 '- ROOT ثبّت إصلاحَي حد قاعدة البيانات وتصريح هوية الطرف في7 ملفات، مع بقاء تحقق UID والحدود والاختبارات القديمة محفوظة. المراجعة المصدرية والفحص الساكن ناجحان؛ التالي الفاشل والمتأثر فقط، دون إعادة87 أو إعلان إغلاق٥/٦.','']
assert doc.read_bytes()==original
for n,p in files.items():(W/n).write_bytes(p.read_bytes())
doc.write_text('\n'.join(ls)+'\n',encoding='utf-8',newline='\n')
assert set(g('diff','--name-only').splitlines())==set(files)|{'docs/HANDOFF.md'}
for a in [('diff','--check'),('add','--',*files,'docs/HANDOFF.md'),
 ('commit','-m','fix(core): normalize startup database refusals at the Store boundary'),('push','origin','claude/p6-attestd-runkinds')]:subprocess.run(['git',*a],cwd=W,check=True)
head=g('rev-parse','HEAD');assert g('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
latest=doc.read_text(encoding='utf-8').splitlines()
replacements=[(prefix,next(x for x in latest if x.startswith(prefix))) for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |')]
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: point to exact current architecture repair source',replacements,
 '- ROOT إصلاحا المعمارية محفوظان على PR48 مع المصدر والأدلة الأصلية؛ الفحص التالي يقتصر على الفاشل والمتأثر. مسودات الاسترجاع تبقى قيد المراجعة والإصلاح، والقبول النهائي والنشر ما زالا مفتوحين.',cleanup_root_summaries=True)
record={'head':head,'main_pointer':main,'pins':{n:sha(W/n) for n in files},'independent_SQL6_review':'e6882636e068638dfc29684d39f81f5d017c5ec89198fcd41bc94950e482eb10',
 'scope_row':'exact import-only nativeuid1120 credentials; 4negativeASTprobes refuser','native':'FAILED2+ACTUALLY_CHANGED_SCOPE_NEXT','phase_closed':False}
(T/'ADOPTED_ARCHITECTURE_REPAIRS.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
