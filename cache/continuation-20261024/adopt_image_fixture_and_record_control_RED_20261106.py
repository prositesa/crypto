from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
B=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
P=B/'implementation/uid/image-context-fixture-20261105/remedy-b715'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(*args):return subprocess.check_output(args,cwd=WORK,encoding='utf-8').strip()
assert sha(P/'SOURCE_READY.json')=='a79f2946cdea94158c11074a21ce3e4e377927531b9587d10b0e3c768678c746'
assert sha(P/'INDEPENDENT_CRITICAL_REVIEW_P6.json')=='0f63640a18260961c2b867826f4989974d27134cd6c24e7742a8a4bd6645d561'
name='tests/unit/deploy/test_image_context.py';source=P/'files'/name;target=WORK/name
assert checked('git','rev-parse','HEAD')=='320317039a2c6a99a9327307bb2c64d7a8acd281'
assert not checked('git','status','--porcelain')
assert sha(target)=='a31d644bbfb920dae27b34682b6215cff9158a0181c1f41efce2f129e2e17602'
assert sha(source)=='c6524bda48e40e73c74be84a9e69eee3522c15e152dec1a9f976b302504e7a35'
native=ROOT/'.cache/continuation-20261024/linux-archives/P6-CONTROL-FIXTURE-3203-20261106/P6-CONTROL-FAILED7-ONLY-ARM-result.json'
result=json.loads(native.read_text(encoding='utf-8'))
assert result['exit']==1 and result['source_archive_identity_held_before_after'] is True
assert result['log_sha256']=='934776f6f81a29214ba7dcd1ebd61bdcc424d38eaa45f5f375cd914aa50a552b'
target.write_bytes(source.read_bytes())
doc=WORK/'docs/HANDOFF.md';old=doc.read_bytes();lines=old.decode('utf-8').splitlines()
status=('Actualcontrolfixture90e561 follow-up failed7-only remains7FAIL on3203/log934776f6/sourceheld; exactcanonicalIDcorrection wasnecessary butINSUFFICIENT, normalizedcleanupunconfirmed underlyingcauseOPEN. '
 'Do not callUID7fixture-onlyresolved; UID owns tracingoriginalownedtaskexception, no hold/ACK/budget/assertrelax orblindretry. All320oldpasses retainedonlytheirinputs. '
 'Afteractualoldimagefixture1FAIL657e adoptONLYWHOLEimagefixturec652/readya79f/IR0f6360: actuale17homes/f789operator, exact20router/26output/operatorrequired, all61assertcount/oldclock259b/wheels/lock/TARGET/restASTheld. '
 'Next nativeoldfailed1+newmissingoperator+concretelyaffectedpurecontext/reorderedrealcopy checks ONLY; unrelatedmodule/320notreplayed. SourceRootimage/builder/Docker/MANIFEST unchanged; fullimageidentityClausegoal stillOPEN.')
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
    i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
    # Supersede the earlier current UID-only causal attribution, retaining
    # original measured failures and exact minimal correction history.
    lines[i]=lines[i].replace('UID7 DATAlegacydetectorId mismatchescanonicalV4 thenvalidcleanupunconfirmed.',
                              'UID7 initiallyhadDATAlegacydetectorId mismatch; canonicalfixaloneprovedinsufficient onactualfailed7followup, underlyingtaskcauseOPEN.')
    lines[i]+=' '+status
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT إعادة السبع بعد تصحيح الاسم بقيت حمراء؛ التصحيح لم يكن كافيًا والسبب الأصلي قيد التتبع، بلا تخفيف لضوابط التنظيف. صُحّحت fixture الصورة فقط بعد شاهد فشلها ومراجعتها؛ التالي نطاقها المحدد، مع حفظ320 نتيجة ناجحة دون إعادة.','']
assert doc.read_bytes()==old
doc.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert set(checked('git','diff','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
for args in [('git','diff','--check'),('git','add','--',name,'docs/HANDOFF.md'),('git','commit','-m','test: refresh exact image context fixture and preserve unresolved control failures'),('git','push','origin','claude/p6-attestd-runkinds')]:subprocess.run(args,cwd=WORK,check=True)
head=checked('git','rev-parse','HEAD');assert checked('git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
record={'head':head,'image_fixture_sha256':sha(target),'production_unchanged':True,
        'control_failed7':'STILL_RED9347; no causalresolution','native_image_fixture':'PENDING','phase_accepted':False}
(P/'ADOPTED_IMAGE_FIXTURE.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
