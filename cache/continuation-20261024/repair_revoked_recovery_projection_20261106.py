from pathlib import Path
import ast,hashlib,json,runpy,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
e=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/revoked-recovery-20261106'
oldresult=json.loads((e/'native-baseline/P6-REVOKED-RECOVERY-CAUSAL-4-X86-result.json').read_text(encoding='utf-8'))
assert oldresult['exit']==1 and not oldresult['before'] and not oldresult['after']
assert oldresult['image_before']==oldresult['image_after']
report=oldresult['summary']['steps']['pytest-A']['report'];assert report['outcomes']=={'failed':4} and report['deselected']==0
assert all('retirement fields only at revocation' in '\n'.join(f['lines']) for f in report['failures'])
p=W/'src/trader/sys/service/brain_account_operation.py';raw=p.read_bytes();s=raw.decode('utf-8')
(e/'brain_account_operation.before.py').write_bytes(raw)
a=s.index('    def recover(self) -> None:');before=s[:a];part=s[a:]
needle='                            "stage": "UNKNOWN",\n                            "previous_operation_record_hash": original_entry.record_hash,'
replacement='''                            "stage": "UNKNOWN",
                            # The original revocation intent remains in its predecessor.
                            # Its stage-only fields cannot describe UNKNOWN history.
                            "reason": None,
                            "context_retirement": None,
                            "previous_operation_record_hash": original_entry.record_hash,'''
assert part.count(needle)==1
new=before+part.replace(needle,replacement)
assert p.read_bytes()==raw;p.write_bytes(new.encode('utf-8'))
oldtree=ast.parse(s);newtree=ast.parse(new)
assert new.replace(replacement,needle)==s
pin={'old':hashlib.sha256(raw).hexdigest(),'new':hashlib.sha256(p.read_bytes()).hexdigest(),'delta':'Only recover UNKNOWN projection clears reason/context_retirement; unchanged schema/prefix custody/guards/resultNone','inverse_exact':True,'causal_log_sha256':oldresult['log_sha256'],'baseline_outcomes':report['outcomes'],'independent_batch_review':'PENDING'}
(e/'SOURCE_DELTA_PROOF.json').write_text(json.dumps(pin,indent=2)+'\n',encoding='utf-8')
for name,args in [('ruff',['ruff','check',str(p)]),('format',['ruff','format','--check',str(p)]),('mypy',['mypy','--follow-imports=silent','--cache-dir',str(e/'mypy-source-cache'),str(p)])]:
 r=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-I','-B','-m',*args],cwd=W,encoding='utf-8',text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 (e/('source-'+name+'.stdout')).write_text(r.stdout,encoding='utf-8');(e/('source-'+name+'.stderr')).write_text(r.stderr,encoding='utf-8');print(name,r.returncode,r.stdout[-1300:],r.stderr[-500:],flush=True);r.check_returncode()
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked']
assert c(W,'git','diff','--name-only')=='src/trader/sys/service/brain_account_operation.py'
doc=W/'docs/HANDOFF.md';original=doc.read_bytes();lines=original.decode('utf-8').splitlines()
note=(' Actual causal4 nativeX86A on7450eb2/full2309GitZIP5a8bcf5c TERMINAL4FAIL/logf0832c33e93b8e8c08604ab2538ed4904f30abec698a97099fccfdc9c04ceb13; '
 'all4 real public recover calls reject retirement fields only at revocation, before new UNKNOWN append; source/ZIP/image beforeAFTER held. '
 'This confirms actual Core projection defect, not Root authentication or native no-spawn evidence; synthetic HUMAN fixture scope remains explicit. '
 'Original RED retained (strictzero-pass floor is secondary finding, not extra test). Minimal production repair now clears ONLY reason/context_retirement at UNKNOWN projection; '
 'original REVOKED record/prefix unchanged and referenced by previous hash, resultNone/provider debt/no retry/no adopted lease/no outbox remain. '
 'Unchanged Domain/Root/UID schema/producer/LOCKED and all old module AST held; source inverse proof and hostRuff/format/mypy1 GREEN. '
 'Changed failed4-only remedy PENDING; no priorwholephase/fullgate upgraded, separate claimed UNKNOWN+NOT_STARTED debt still OPEN. Integrated independent review debt carried to final batch.')
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 ids=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ids)==1;i=ids[0]
 lines[i]=lines[i].replace('Production recover remains UNCHANGED. First nativeX86A new4 is PENDING;','At test-only7450 production recover was unchanged; first nativeX86A four now failed at the confirmed stage-field frontier;')
 lines[i]=lines[i].replace('Native causal result pending;','Native causal result now4FAIL confirmed;')
 lines[i]=lines[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
idx=lines.index('## ملخص للمستخدم (Arabic summary for the user)');lines.insert(idx+2,'- ROOT ثبت عطل استعادة الإلغاء فعليًا في الحالات الأربع: حقول مرحلة REVOKED كانت تُنسخ إلى UNKNOWN فيرفضها المخطط. صُحح الإسقاط فقط مع حفظ سجل الإلغاء الأصلي والدَّين ومنع إعادة التنفيذ؛ فحص العلاج هو التالي.')
assert doc.read_bytes()==original;doc.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add','src/trader/sys/service/brain_account_operation.py','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','fix: preserve revocation history while recovering unknown account operations'],cwd=W,check=True)
head=c(W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert c(W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
mainlines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();repl=[]
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 value=next(x for x in lines if x.startswith(prefix));repl.append((prefix,value.rstrip(' |')+' Actual repair source '+head+'.'+(' |' if prefix.startswith('|') else '')))
main=h['update'](R,c(R,'git','rev-parse','HEAD'),'docs: record confirmed revoked recovery failure and exact projection repair',repl,
 '- ROOT استعادة الإلغاء فشلت أربع مرات على المصدر القديم لنفس السبب المحدد، والأدلة محفوظة. صُحح حقلا الانتقال فقط على فرع٦، وتحققنا من المخطط ومنع إعادة التنفيذ؛ فحص الحالات المعالجة يبدأ الآن.')
(e/'REPAIR_SOURCE_RECORD.json').write_text(json.dumps({'head':head,'main':main,**pin},indent=2)+'\n',encoding='utf-8')
target=e/'native-remedy'
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(target)],cwd=R,check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(target),'P6-REVOKED-RECOVERY-REMEDY-4-X86','A','tests/unit/brain/test_account_operation_journal.py::test_restart_after_revocation_preserves_unknown_debt_without_replaying'],cwd=R,check=True)
