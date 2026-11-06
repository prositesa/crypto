from pathlib import Path
import subprocess,runpy,json,hashlib
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked']
name='tests/unit/brain/test_account_operation_journal.py'; assert c(W,'git','diff','--name-only')==name
source='src/trader/sys/service/brain_account_operation.py';assert not c(W,'git','diff','--',source)
p=W/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
note=(' Causal stage test-only: four literal revocation reasons use real append/replay, actual guarded context/current retirement and fresh actual AccountOperationOwner.recover; '
 'no Root/UID admission authority is inferred from synthetic HUMAN fixture. All original module AST exact. Ruffcheck/format/mypy1 GREEN; initial format-only RED/blank-line frontier saved. '
 'Production recover remains UNCHANGED. First nativeX86A new4 is PENDING; assert original REVOKED prefix bytes/hash/reason/uncertainty remain, UNKNOWN drops stage-only fields with resultNone, '
 'second recovery idempotent/no outbox change/no file recreation/no pending lease and provider debt remains refused. No source fix or gate upgrade yet.')
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 ids=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ids)==1;i=ids[0];lines[i]=lines[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
idx=lines.index('## ملخص للمستخدم (Arabic summary for the user)');lines.insert(idx+2,'- ROOT أُضيفت أربع حالات لإثبات عطل استعادة الإلغاء على المصدر القديم، والفحوص الساكنة ناجحة. المصدر التنفيذي لم يتغير؛ التشغيل الفعلي المحدد هو الخطوة التالية.')
assert p.read_bytes()==old;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','test: exercise restart over actual revoked account journal stages'],cwd=W,check=True)
head=c(W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert c(W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
mainlines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();repl=[]
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 line=next(x for x in mainlines if x.startswith(prefix));repl.append((prefix,line.rstrip(' |')+note+' Actual test-stage '+head+'.'+(' |' if prefix.startswith('|') else '')))
main=h['update'](R,c(R,'git','rev-parse','HEAD'),'docs: point to actual revoked restart causal stage',repl,'- ROOT حُفظت حالات استعادة الإلغاء الأربع على فرع المرحلة ٦ قبل تصحيح الإنتاج؛ فحوصها الساكنة نجحت، والتشغيل المحدد جارٍ بعد تجميد المصدر.')
e=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/revoked-recovery-20261106'
(e/'CAUSAL_STAGE.json').write_text(json.dumps({'source':head,'main_record':main,'test_sha256':hashlib.sha256((W/name).read_bytes()).hexdigest(),'production_sha256':hashlib.sha256((W/source).read_bytes()).hexdigest(),'native':'PENDING'},indent=2)+'\n',encoding='utf-8')
target=e/'native-baseline'
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(target)],cwd=R,check=True)
print('FREEZE_READY',target,flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(target),'P6-REVOKED-RECOVERY-CAUSAL-4-X86','A',name+'::test_restart_after_revocation_preserves_unknown_debt_without_replaying'],cwd=R,check=True)
