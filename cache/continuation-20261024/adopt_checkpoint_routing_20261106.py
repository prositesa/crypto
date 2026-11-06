from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
P=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/e11/checkpoint-routing-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(*args):return subprocess.check_output(args,cwd=WORK,encoding='utf-8').strip()
assert sha(P/'SOURCE_READY.json')=='2ade7871b824f109d7f778b7d55ae3ca6a93fe7befcc1dfe5d2f9f243123a367'
assert sha(P/'INDEPENDENT_CRITICAL_REVIEW_P6.json')=='8ee30bc1a9fea1099f0f4502a69c911ee9b119df4bb8a20f683f311aaa817683'
ready=json.loads((P/'SOURCE_READY.json').read_text(encoding='utf-8'))
assert checked('git','rev-parse','HEAD')=='29c1e2e3eb8154a07cc3e7304a0d330bb1cbfec5'
assert not checked('git','status','--porcelain')
for name,pins in ready['pins'].items():
    assert sha(WORK/name)==pins['original']
    assert sha(P/'files'/name)==pins['candidate']
for name in ready['pins']:(WORK/name).write_bytes((P/'files'/name).read_bytes())
doc=WORK/'docs/HANDOFF.md';old=doc.read_bytes();lines=old.decode('utf-8').splitlines()
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
    i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
    lines[i]+=(' AFTERactualCore17RED4776 +Rootlease46/ready2ade/sourceIR8ee30, adopt3only: journal6704 sharedmoderncheckpoint selection for bothwriter+reader fromcanonicalLegacyRecordKind+existingv2predicate; _day_for delegatesunchanged. '
              'Legacy18/Domain/schema/recordformats/unknown-kind/wrongcount/state/autoheal rules unchanged. SharedDATA INTENTfixture3559 onlyexplicitnullable4None; WHOLEjournaltestaf005 alloldASTheld+9publicappend/checkpoint/reopen/dayroll/hashvalidcorruption cases. '
              'Originalpublicationhashfailedoracle unchanged. ActualfailedCore17+new/actuallyaffectedcheckpointscope+UIDfailed7 afterJSONfixture correction NEXT. No320replay/fresh344GREEN/phaseapproval fromstatic orsourceIR.')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT أدخل إصلاح checkpoint الحقيقي مع تحقق القراءة والكتابة المتوافق، وبيانات fixture الأربع الناقصة فقط. المراجعة المستقلة والفحص الساكن ناجحان، والمخطط والاختبارات القديمة محفوظة. التالي الفاشل والمتأثر فعليًا؛ لا إعادة320 أو قبول كامل قبل النتائج.','']
assert doc.read_bytes()==old
doc.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert set(checked('git','diff','--name-only').splitlines())==set(ready['pins'])|{'docs/HANDOFF.md'}
for args in [('git','diff','--check'),('git','add','--',*ready['pins'],'docs/HANDOFF.md'),('git','commit','-m','fix(brain): route nonlegacy journal kinds through modern checkpoints'),('git','push','origin','claude/p6-attestd-runkinds')]:subprocess.run(args,cwd=WORK,check=True)
head=checked('git','rev-parse','HEAD');assert checked('git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
record={'head':head,'pins':{n:sha(WORK/n) for n in ready['pins']},'review':'8ee30bc1a9fea1099f0f4502a69c911ee9b119df4bb8a20f683f311aaa817683',
        'original_native_RED_preserved':True,'next':'failed24+actuallyaffectedcheckpoint only, no320replay','native':'PENDING','phase_accepted':False}
(P/'ADOPTED_CHECKPOINT_ROUTING.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
