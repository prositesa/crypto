from pathlib import Path
import ast
import hashlib
import json
import subprocess
import tomllib

root=Path('C:/Users/NSDAA/CRYPTO')
repo=root/'.claude/worktrees/wf_9d669769-6a3-9'
evidence=root/'.cache/p6-full-closure/runtime-transport-policy-v1'
test=repo/'tests/safebox/attestd/test_transport_policy.py'
before=test.read_bytes()
assert hashlib.sha256(before).hexdigest()=='ce8803a8c824f1772a81b38b20e2bd83b15d2768bbd8dc9d55dddabcfca0072a'
text=before.decode('utf-8')
text=text.replace('import tempfile\n','import tempfile\nimport time\n',1)
old='def _write_and_restore_mtime(path: Path) -> None:\n    before = path.lstat()\n'
new=old+'    # Actual inode ctime can share a kernel clock tick with fixture creation.\n    # Schedule the real write later; retain every metadata/refusal assertion.\n    time.sleep(0.02)\n'
assert text.count(old)==1
text=text.replace(old,new,1)
a=ast.parse(before.decode('utf-8'))
b=ast.parse(text)
old_nodes={n.name:ast.dump(n,include_attributes=False) for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
new_nodes={n.name:ast.dump(n,include_attributes=False) for n in b.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
assert set(old_nodes)==set(new_nodes)
assert {k for k in old_nodes if old_nodes[k]!=new_nodes[k]}=={'_write_and_restore_mtime'}
original=next(n for n in a.body if isinstance(n,ast.FunctionDef) and n.name=='_write_and_restore_mtime')
changed=next(n for n in b.body if isinstance(n,ast.FunctionDef) and n.name=='_write_and_restore_mtime')
del changed.body[1]
assert ast.dump(original,include_attributes=False)==ast.dump(changed,include_attributes=False)
(evidence/'failed-ctime-fixture-before.py').write_bytes(before)
test.write_text(text,encoding='utf-8',newline='\n')
new_sha=hashlib.sha256(test.read_bytes()).hexdigest()
mf=repo/'src/trader_safebox/data/MANIFEST.toml'
old_mf=mf.read_text(encoding='utf-8')
needle='path = "tests/safebox/attestd/test_transport_policy.py"\nkind = "FILE"\nsha256 = "'+hashlib.sha256(before).hexdigest()+'"'
assert old_mf.count(needle)==1
new_mf=old_mf.replace(needle,needle.replace(hashlib.sha256(before).hexdigest(),new_sha),1)
one=tomllib.loads(old_mf); two=tomllib.loads(new_mf)
changed_rows=[(a,b) for a,b in zip(one['file'],two['file'],strict=True) if a!=b]
assert len(changed_rows)==1 and changed_rows[0][0]['path']==test.relative_to(repo).as_posix()
assert {k:v for k,v in one.items() if k!='file'}=={k:v for k,v in two.items() if k!='file'}
mf.write_text(new_mf,encoding='utf-8',newline='\n')
static=[]
for args in (('check','--no-cache'),('format','--check')):
    done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(test)],capture_output=True,text=True,encoding='utf-8',check=False)
    static.append({'args':args,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr})
    (evidence/'ctime-repair-static.json').write_text(json.dumps(static,indent=2)+'\n',encoding='utf-8',newline='\n')
    if done.returncode:
        print(done.stdout,done.stderr)
        raise SystemExit(done.returncode)
handoff=repo/'docs/HANDOFF.md'
lines=handoff.read_text(encoding='utf-8').splitlines()
note=' RootSafeBoxctime fixture repairedONLYrealscheduling20msbeforewrite; alloldfunctions/assertionsbyte/ASTheld exceptoneinsertedreal sleep, productionreader65696890unchanged. TestSHA'+new_sha+'; MFoneFILEhashonly, original65ddREDpreserved; rerunONLYfailedRootcohortnext, priorordinary244/Image12retained. No native repair PASS yet.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 IMAGE transport policy and trusted startup budgets |'):
    i=next(i for i,l in enumerate(lines) if l.startswith(prefix))
    lines[i]=lines[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:'))
lines[i]='- 2026-10-30: شُغّل ثلاثة مساعدين داخل السادسة بملفات منفصلة. نجح244فحصًا و12شاهدRootللصورة؛ أُصلح توقيت شاهدSafeBoxالفاشل مع حفظ جميع تأكيداته، وفحص إصلاحه هو التالي. قبول المرحلة والنشر مفتوحان.'
handoff.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(evidence/'ctime-repair-proof.json').write_text(json.dumps({'old_test_sha256':hashlib.sha256(before).hexdigest(),'new_test_sha256':new_sha,'production_unchanged':True,'old_assertions_exact':True,'only_one_real_sleep_inserted':True,'manifest_only_one_FILE_hash':True,'native_status':'UNRUN'},indent=2)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add',test.relative_to(repo).as_posix(),mf.relative_to(repo).as_posix(),'docs/HANDOFF.md'],['git','commit','-m','test(p6): schedule real custody mutation after the creation clock tick'],['git','push','origin','claude/p6-attestd-runkinds']):
    subprocess.run(argv,cwd=repo,check=True)
