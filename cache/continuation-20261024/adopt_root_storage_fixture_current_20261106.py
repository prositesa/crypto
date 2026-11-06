from pathlib import Path
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
F=P/'implementation/p6/v3/native-preparation/root-storage-fixture-remedy-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def g(*a):return subprocess.check_output(['git',*a],cwd=W,encoding='utf-8').strip()
assert sha(F/'SOURCE_READY.json')=='d9b0819705f2d552199332a1f55a693122071de06153ebf89c5d76799e602f2e'
assert sha(F/'INDEPENDENT_DELTA_REVIEW_UID.json')=='d880c6e3dae0308f4a0d9ced12f56645c1b33458abe434abd42488c4b19bc495'
name='tests/unit/deploy/test_brain_account_operation_lifecycle.py'
assert g('rev-parse','HEAD')=='9bf9afa319faeaf6001c714c62ba0e07d19f9708' and not g('status','--porcelain')
assert sha(W/name)=='9cb9e320b7a5d6b22fa5cffe0eb0fdaac76f18c2af40c204e16594de2854a886'
assert sha(F/'files'/name)=='e8c3fcd143733965405bb42b231ba045819589ac6cbead61f5fdbb8fa27e5554'
doc=W/'docs/HANDOFF.md';original=doc.read_bytes();ls=original.decode('utf-8').splitlines()
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
    i=next(i for i,x in enumerate(ls) if x.startswith(prefix))
    ls[i]+=(' ACTUALRootstorage896nativeRED27b9 retained/source+imageheld/tar84ff: nativeEEXIST mapsunchangedhomes e17 toexactAccountHeldErrorACCOUNT_RECORD_ALREADY_EXISTS. '
        'AfterIRd880 adoptONLY WHOLEfixturee8c3 oneanchoredtypedexception correction, alloldasserts/ordinary/replayAST/prodheld. '
        'Same2manualcontrols NEXT oncurrentcommittedsource, notalreadyqualified; latercontrols previouslyuncollected. No ordinary51/helper2/policy7 replay fromfixture-onlychange. '
        'Currentmainordinaryintegration9bf9 verified/own46exact/upstream49exact/tripwire35a8; actualaffected36architecturefunctions next beforefullgate. Lookup29authors cacheonly, no actualsourceadoption duringnativecheck.')
i=ls.index('## ملخص للمستخدم (Arabic summary for the user)');ls[i+2:i+2]=[
 '- ROOT دُمج آخر main في نفس PR48 وحُفظت الملفات الـ46. ثُبّت تصحيح توقع الاستثناء في فحص التخزين بسطر واحد بعد المراجعة؛ الفشل الأصلي محفوظ وإعادة ضابطي Root ما زالت مطلوبة. لا قبول مرحلي من ذلك.','']
assert doc.read_bytes()==original
(W/name).write_bytes((F/'files'/name).read_bytes());doc.write_text('\n'.join(ls)+'\n',encoding='utf-8',newline='\n')
assert set(g('diff','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
for a in [('diff','--check'),('add','--',name,'docs/HANDOFF.md'),('commit','-m','test(root): require exact duplicate-publication refusal contract'),('push','origin','claude/p6-attestd-runkinds')]:subprocess.run(['git',*a],cwd=W,check=True)
head=g('rev-parse','HEAD');assert g('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
latest=doc.read_text(encoding='utf-8').splitlines()
replacements=[(prefix,next(x for x in latest if x.startswith(prefix))) for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |')]
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: record current P6 main integration and exact storage fixture repair',replacements,
 '- ROOT دُمجت تحديثات main في PR48 مع حفظ المصدر وصلاحياته. تصحيح فحص التخزين المحدد محفوظ؛ التالي ضابطا Root وفحوص المعمارية المتأثرة. المصدر الجديد لاسترجاع النتيجة قيد الكتابة بملفات منفصلة، وبوابات٥/٦ والنشر النهائي ما زالت مفتوحة.',cleanup_root_summaries=True)
record={'head':head,'main_pointer':main,'fixture_sha256':sha(W/name),'original_Root_RED':'27b9/sourceimageheld/retained84ff',
 'next':'same2Rootmanual+currentaffected36architecture; no wholeacceptance','phase_closed':False}
(F/'ADOPTED_CURRENT_MAIN.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
