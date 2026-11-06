from pathlib import Path
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');T=R/'.claude/worktrees/p6-sbox-role-bootstrap'
C=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/group-field-remedy-v2'
def git(*args):return subprocess.check_output(['git',*args],cwd=T,encoding='utf-8').strip()
assert git('rev-parse','HEAD')=='17827365fee93f64f7813f1b31237b1acbcad797' and not git('status','--porcelain')
ready=json.loads((C/'SOURCE_READY.json').read_text(encoding='utf-8'));pin=hashlib.sha256((C/'SOURCE_READY.json').read_bytes()).hexdigest()
data=(C/'files'/ready['path']).read_bytes();assert hashlib.sha256(data).hexdigest()==ready['after_sha256']
path=T/ready['path'];old=path.read_bytes();assert hashlib.sha256(old).hexdigest()==ready['before_sha256']
doc=T/'docs/HANDOFF.md';before=doc.read_text(encoding='utf-8');lines=before.splitlines()
extra=(' RootstrictGroupfield fixturef63f9a99 READY'+pin+' adopted: uniqueactualGroupsfield whitespace-tokenvector mustequal[[]]; missing/duplicate/anynonempty remainsREFUSED. Boundedcount/fieldprefixmetadata only; no product/nativeUID/caps/peer/budget/cleanup change. Exactallother17native+64wholeoldAssertAST/order andinverseWHOLEmodule preserved. ElevenDATAempty/space/nonempty/foreign/duplicate/missing controls andWHOLE1Ruff-format/strictmypyGREEN. OriginalcompositelintREDpreserved/group-field-remedy-v1; newv2guardlistoraclefixedwithoutwaiver. ActualnativeGroupsvalue andcauseUNKNOWN untilnewmanual; no oldREDupgrade. Per-sliceindependentreviewblockingwaived, laterintegratedbatchreviewdebt remainsbeforemerge. Necessarychangedmanual ONLY next; Rootownsonefile/sourcefreeze, no earlierpassedcohortreplay.')
for prefix in ['- **P6 actual sbox role bootstrap CURRENT','| P6 actual sbox role bootstrap |']:
    idx=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(idx)==1;i=idx[0]
    lines[i]=lines[i][:-2]+extra+' |' if lines[i].endswith(' |') else lines[i]+extra
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
lines.insert(mark+2,'- ROOT فحص المجموعات أصبح يقرأ الحقل الفعلي ويشترط مجموعة فارغة واحدة بالضبط؛ لا سماح بأي مجموعة إضافية. الفحوص الثابتة والضوابط السلبية نجحت؛ تشغيل الحالة المتأثرة يأتي بعد تثبيت المصدر، والقبول النهائي ما زال مفتوحًا.')
assert doc.read_text(encoding='utf-8')==before and path.read_bytes()==old
path.write_bytes(data);doc.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
assert set(git('diff','--name-only').splitlines())=={ready['path'],'docs/HANDOFF.md'}
git('diff','--check');subprocess.run(['git','add',ready['path'],'docs/HANDOFF.md'],cwd=T,check=True)
subprocess.run(['git','commit','-m','test: require the actual unique empty native group field'],cwd=T,check=True)
branch=git('branch','--show-current');subprocess.run(['git','push','origin',branch],cwd=T,check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/'+branch).split()[0]==head
(C/'ADOPTION.json').write_text(json.dumps({'head':head,'ready_sha256':pin,'fixture_sha256':ready['after_sha256'],'status':'COMMITTED_PUSH_VERIFIED'})+'\n',encoding='utf-8')
print(head)
