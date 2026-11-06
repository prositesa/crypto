from pathlib import Path
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=W,encoding='utf-8').strip()
items=[(P/'e11/provider-busy-fixture-v1','tests/unit/brain/test_account_operation_journal.py',
 '172a701e14f8db9bd061c7883a62cd475a5c77a2ae818502b767494b9de97ef3',
 'e261eddabcdae82b13d1ac184ceaa14c61977d59fdbd0838ffb5c18032b9c65e',
 '1a9f8f894bd36ea279271c3fceb0c6ca85d8109ec89b75c4c3b595e94c2f3c64',
 '6b28fb9318ed198be8c43b0804d81b0827b5b652d5db926e6b28ff49c5585960'),
 (P/'uid/control-cancel-fixture-896-remedy-v3-20261106','tests/unit/brain/test_account_operation_control.py',
 '7a307b9f296284573ac7d2f8bf607a517e8fa2b0667ecc5d126c757a4eea8532',
 '9376a380297971d58b3945d71db0ad0960426306e350efa1020f1e2b3d9a8f31',
 'e80cefcdcc0930dcf468448595ad189d5f637c6d95312a4b58080f50140b1a8d',
 '8ae5a89534cbb074feb72a3a3f0b10c37c433209bb49cbe3662d8d54c07b9308')]
assert git('rev-parse','HEAD')=='e3905676d257bf5ebb422ddc829eca66d7586dec' and not git('status','--porcelain')
for folder,n,old,new,ready,ir in items:
    assert sha(folder/'SOURCE_READY.json')==ready
    assert sha(folder/'INDEPENDENT_DELTA_REVIEW_P6.json')==ir
    assert sha(W/n)==old and sha(folder/'files'/n)==new
doc=W/'docs/HANDOFF.md';old=doc.read_bytes();lines=old.decode('utf-8').splitlines()
suffix=(' AFTER exacttrace+IR6b28/8ae5 adoptONLYtwoWHOLEfixtures e261/9376: publicBrainAdmin samebase/runtime/SettingsFile/actualowner.contexts beforebind forCore4; '
 'cancelmodel_validate_json(canonical_bytes(fields)) samepayload forUID5. All44Coreasserts+otherfixtureAST/asserts/production/schema/budgets held. '
 'Actualfailed9ONLY next; old32+320/image4 retained, no newpass inferred.')
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
    i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
    lines[i]=lines[i].replace('Owners diagnose minimal exact cause/cache proposal, no new feature expansion or unchanged32/320/image4 replay.',
        'Remaining9 actualfixturecauses confirmed; reviewedminimalfixtures nowadopted, actualfailed9ONLY verification NEXT.')+suffix
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT ثبّت تصحيحي تركيب سياق الفحص والتحقق من JSON بعد المراجعة المستقلة، بملفين كاملين والتأكيدات والمصدر الإنتاجي محفوظة. التالي الحالات التسع الفاشلة فقط؛ لا نجاح مفترض أو إغلاق٥/٦.','']
assert doc.read_bytes()==old
for folder,n,original,new,ready,ir in items:(W/n).write_bytes((folder/'files'/n).read_bytes())
doc.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert set(git('diff','--name-only').splitlines())=={x[1] for x in items}|{'docs/HANDOFF.md'}
for a in [('diff','--check'),('add','--',*[x[1] for x in items],'docs/HANDOFF.md'),
 ('commit','-m','test(brain): align account-operation fixtures with actual native composition'),
 ('push','origin','claude/p6-attestd-runkinds')]:subprocess.run(['git',*a],cwd=W,check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
latest=doc.read_text(encoding='utf-8').splitlines()
replacements=[(prefix,next(x for x in latest if x.startswith(prefix))) for prefix in
 ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |')]
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: point to reviewed remaining-nine fixture repairs',replacements,
 '- ROOT تصحيح الحالات التسع محفوظ على فرع PR48؛ فحص الراوتر التالي يقتصر على الفاشل، مع إبقاء32 و320 وفحوص الصورة4 بلا إعادة. القبول الكامل والنشر النهائي ما زالا مفتوحين.')
record={'head':head,'main_pointer':main,'pins':{x[1]:sha(W/x[1]) for x in items},
 'production_unchanged':True,'native':'FAILED9_ONLY_NEXT; NO_SUCCESS_INFERENCE','phase_closed':False}
(P/'REMAINING9_FIXTURES_ADOPTED_20261106.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
