from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
P=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/uid/control-fixture-3203-remedy-v2-20261106'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(*args):return subprocess.check_output(args,cwd=WORK,encoding='utf-8').strip()
assert sha(P/'SOURCE_READY.json')=='6eb0868e56e0d359934fd8552a892c3051213a3dc291d340e17aaccddb1c31f2'
assert sha(P/'INDEPENDENT_DELTA_REVIEW_P6.json')=='d61967f5cbd39fb7dc6564c8b5b67cc15d6dff6850640a1fdf20ade8e84903d0'
ready=json.loads((P/'SOURCE_READY.json').read_text(encoding='utf-8'))
name=ready['candidate']['path'];target=WORK/name;source=P/'files'/name
assert checked('git','rev-parse','HEAD')=='297515712d540f234211a3f0ce424391f320c2ff'
assert not checked('git','status','--porcelain')
assert sha(target)==ready['candidate']['original_actual3203_sha256']
assert sha(source)==ready['candidate']['sha256']
for n,d in ready['basis']['sourcepins'].items():assert sha(WORK/n)==d
target.write_bytes(source.read_bytes())
doc=WORK/'docs/HANDOFF.md';old=doc.read_bytes();lines=old.decode('utf-8').splitlines()
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
    i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
    lines[i]+=(' AFTERactualsecond7RED9347, adoptONLYWHOLEcontrolfixture7a307/readiness6eb086/peer d6190: existingcanonical_bytes import +model_validate_json(canonical_bytes(value)) matchesactualproductionwire strictJSON path. '
              'Identicalpayload/schema/asserts/hold/ACK/budgets/prod, fullbyte/ASTtwo-nodeproof. AuthorizedhostpureDATAmissing enum/tuple diagnosis isnotnativeapproval. Both7RED retained; exactfailed7-onlynative NEXT, no320replay/no344GREEN.')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT أصلح مسار إنشاء fixture التحكم ليطابق التحقق الصارم من JSON في الإنتاج، بعد توثيق سبب رفض enum وtuple دون تغيير البيانات أو المخطط. السبع ما زالت حمراء حتى تشغيلها فعليًا؛ إعادتها وحدها هي التالية.','']
assert doc.read_bytes()==old
doc.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert set(checked('git','diff','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
for args in [('git','diff','--check'),('git','add','--',name,'docs/HANDOFF.md'),('git','commit','-m','test: construct account control fixture through the real JSON schema boundary'),('git','push','origin','claude/p6-attestd-runkinds')]:subprocess.run(args,cwd=WORK,check=True)
head=checked('git','rev-parse','HEAD');assert checked('git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
out={'head':head,'fixture':sha(target),'production_unchanged':True,'native_failed7':'PENDING_NOT_ACCEPTED','phase_accepted':False}
(P/'ADOPTED_FIXTURE_V2.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps(out),flush=True)
