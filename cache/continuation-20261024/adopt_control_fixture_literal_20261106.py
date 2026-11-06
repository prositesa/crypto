from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
B=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
P=B/'implementation/uid/control-fixture-b715-remedy-20261106'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(*args):return subprocess.check_output(args,cwd=WORK,encoding='utf-8').strip()
assert sha(P/'SOURCE_READY.json')=='906d123a394a257ff37ff433d8b0dda6175f78ba4362887e002a38c9d3704b9c'
assert sha(P/'INDEPENDENT_CRITICAL_REVIEW_P6.json')=='c36f484df4c54decda284a92a1348358b792e53c6a87df9c7cd4e1851d81803f'
ready=json.loads((P/'SOURCE_READY.json').read_text(encoding='utf-8'))
name=ready['candidate']['path'];source=P/'files'/name;target=WORK/name
assert checked('git','rev-parse','HEAD')=='cae666f296aff3ada6eb52a86c57f4eb7bde3b6b'
assert not checked('git','status','--porcelain')
assert sha(source)==ready['candidate']['sha256'] and sha(target)==ready['candidate']['original_sha256']
old=target.read_bytes();new=source.read_bytes()
assert old.replace(b'"CLAUDE_AUTH_STATUS_JSON"',b'"CLAUDE_AUTH_STATUS_JSON_V1"',1)==new
for path,pin in ready['static']['dependency_pins'].items():assert sha(WORK/path)==pin
target.write_bytes(new)
doc=WORK/'docs/HANDOFF.md';before=doc.read_bytes();lines=before.decode('utf-8').splitlines()
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
    i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
    lines[i]+=(' AFTERactual7FAIL/readiness906d/independentc36f0 adoptONLYWHOLEcontrolfixture90e561: ONEdeclaredDATA detectorId canonical_V1 literal, allotherbytes/assert/budgets/proddeps unchanged. '
              'Consumerqualificationonlyfailed7 affected; passedunconfirmedguard raisesbeforeliteral/noadditionalaffected. FIRSTnativefailed7-only NEXT; no320replay/no344GREEN/fullphase.')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT صحّح قيمة DATA واحدة في fixture التحكم بعد فشل السبع فعلًا ومراجعة مستقلة؛ الإنتاج والتأكيدات والمهل لم تتغير. التالي السبع الفاشلة فقط، والـ320 الناجحة محفوظة ولا تُعاد.','']
assert doc.read_bytes()==before
doc.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert set(checked('git','diff','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
for args in [('git','diff','--check'),('git','add','--',name,'docs/HANDOFF.md'),('git','commit','-m','test: bind account-operation control fixture to canonical detector id'),('git','push','origin','claude/p6-attestd-runkinds')]:subprocess.run(args,cwd=WORK,check=True)
head=checked('git','rev-parse','HEAD');assert checked('git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
result={'head':head,'fixture_sha256':sha(target),'production_unchanged':True,'old_native7FAIL_retained':True,
        'independent_review':'c36f484df4c54decda284a92a1348358b792e53c6a87df9c7cd4e1851d81803f','native_failed7':'PENDING','phase_accepted':False}
(P/'ADOPTED_FIXTURE.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
