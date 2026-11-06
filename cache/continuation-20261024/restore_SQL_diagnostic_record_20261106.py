from pathlib import Path
import hashlib
import json
import runpy
import shutil
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
A=R/'.cache/continuation-20261024/linux-archives/P6-SQL-OPEN-DIAGNOSTIC-20261106'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert api['checked'](W,'git','rev-parse','HEAD')=='7d0899e5b5d100393dde1f08107ba98647225cf3'
assert not api['checked'](W,'git','status','--porcelain')
result=json.loads((A/'P6-SQL-OPEN-DIAG-ONLY-ARM-result.json').read_text(encoding='utf-8'))
assert result['source_archive_identity_held_before_after'] and result['exit']==1
assert sha((A/'P6-SQL-OPEN-DIAG-ONLY-ARM.log').read_bytes())=='536151d524a77b7888eabafd976ab6d2b30d4b6d4b444981ea51d20d4159f332'
raw=C/'.cache/linux-gate/P6-SQL-OPEN-DIAG-ONLY-ARM/run-0001'
receipt=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert receipt['router']['removed'] and receipt['complete'] and receipt['steps']['pytest-B']['report']['outcomes']=={'failed':1}
target=A/'router-receipts';target.mkdir(exist_ok=True)
for f in raw.iterdir():
    if f.is_file():
        dest=target/f.name
        if dest.exists():assert dest.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,dest)
name='tests/unit/service/test_admin_composition.py'
original=subprocess.check_output(['git','show','6215c30dee3dfced6385225d4baec10c94b953e9:'+name],cwd=W)
assert sha((W/name).read_bytes())=='4584be6795435e7282e7270ff83a4dad4bfe2d4bda028dacfeb049846eaccf75'
(W/name).write_bytes(original)
assert sha(original).startswith('74c8579a')
diag=('OFFICIAL diagnostic7d0899e5b exactONE[open] again1FAIL/0PASS/log536151d524a77b7888eabafd976ab6d2b30d4b6d4b444981ea51d20d4159f332, '
 'nativeaarch64Py3.14.8/realGit2309ZIP14374b2f source+archive beforeAFTERheld, strictRED/complete/removedtrue, bootstraponlysecretname1/no packskips. '
 'Originalfailure entered[] BEFOREintendedSQL reproduced; safe32eventtrace overflowTRUE => TRUNCATED_UNKNOWN, exactcaughtprereqNOTestablished, no product/fixture/environmentcause inference. '
 'THISRESTORECOMMIT restoresWHOLEtest_admin_composition byteEXACT6215/74c8579a, removingtemporarytrace4584 withordinarycommit; no productionlogic changes, all67asserts/factorycall/budgets retained. '
 'OriginalARM52=51PASS1FAIL24c1 preserved; no51replay/no acceptance upgrade. Rawrouter-receipts savedcanonical. UID authorowns cache-only narrowerEXCEPTIONeventdiagnosticV3, sourceadoption/nativepending. No power/RouterOS/productdata changes.')
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
pfx='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
state=next(x for x in lines if x.startswith(pfx)).split(':** ',1)[1]
start=state.index('CURRENT assembledproduction source6215')
state='CURRENT THISRESTORECOMMIT removes temporarydiagnostic and restoresallproduction/testsource EXACTqualified6215 (docsadvance). '+state[start:]
old='OnlySafetySQL[open] failsBEFOREtargetentered[], caughtprereqUNKNOWN553e9527; Root/UID oneWHOLEdiagnosticclaim8c0, initialdiagIRc307 OPENoverflow-completeness, narrowv2fixauthoring, no newnative/no51replay/no budget/guardchange.'
new='OnlySafetySQL[open] remainsREDbeforetargetentered[]; exactONEofficialdiag7d0899 reproduces1FAIL536151 buttraceoverflowTRUNCATED_UNKNOWN; WHOLEtest restored74c8579a, allproductionlogicEXACT6215. Cache-onlyV3exceptionsplan underUID, no51replay/no budget/guardchange.'
assert old in state;state=state.replace(old,new)
repls=[('- **P6 Safety SQL open pretarget diagnostic CURRENT','- **P6 Safety SQL open pretarget diagnostic CURRENT (Root01a187fc / UID author / win-naji):** '+diag),
 ('| P6 Safety SQL open pretarget diagnostic |','| P6 Safety SQL open pretarget diagnostic | Root01a187fc / UID author / win-naji | '+diag+' |'),
 (pfx,pfx+' (Root01a187fc / win-naji; PR48DRAFT):** '+state),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+state+' |')]
for key,value in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(key)];assert len(ix)==1;lines[ix[0]]=value
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT عطلSQL تكرر في الفحص الرسمي المحدد على الراوتر؛ التشخيص تجاوز سعته، فالسبب ما زال مجهولًا والنتيجة حمراء. حُفظت الأدلة وأُزيل التشخيص المؤقت بإعادة ملف الاختبار الأصلي كاملًا. نطاق٤٢٤ السابق ناجح، وبقية القبول الكامل مفتوحة؛ SI11/SI12 ليستا شرطًا للإطلاق الأولي ل٥/٦.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: restore original Safety fixture after bounded diagnostic RED'],cwd=W,check=True)
restored=api['checked'](W,'git','rev-parse','HEAD')
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==restored
assert (W/name).read_bytes()==original
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: preserve reproduced SQL failure and ordinary diagnostic removal',
 [(k,v.replace('THISRESTORECOMMIT',restored)) for k,v in repls],summary,cleanup_root_summaries=True)
(A/'DIAGNOSTIC_TERMINAL_AND_RESTORATION.json').write_text(json.dumps({'diagnostic_source':'7d0899e5b5d100393dde1f08107ba98647225cf3','restored_source':restored,'main':main,'original_restored_sha256':sha(original),'native':'1FAIL','cause':'TRUNCATED_UNKNOWN','phase_accepted':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'restored':restored,'main':main,'raw_saved':str(target)}),flush=True)
