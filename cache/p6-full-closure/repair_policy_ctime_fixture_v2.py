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
before=(evidence/'failed-ctime-fixture-before.py').read_bytes()
assert hashlib.sha256(before).hexdigest()=='ce8803a8c824f1772a81b38b20e2bd83b15d2768bbd8dc9d55dddabcfca0072a'
failed_candidate=test.read_bytes()
assert b'time.sleep(0.02)' in failed_candidate
(evidence/'failed-ctime-fixture-sleep-static.py').write_bytes(failed_candidate)
(evidence/'ctime-repair-static-sleep-failure.json').write_bytes((evidence/'ctime-repair-static.json').read_bytes())
text=before.decode('utf-8').replace('import tempfile\n','import tempfile\nimport time\n',1)
old='''    before = path.lstat()
    path.write_bytes(_document(cancel_timeout_ms=30001))
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    after = path.lstat()
    assert after.st_size == before.st_size
'''
new='''    before = path.lstat()
    # Retry actual writes only until the kernel reports a different ctime tick.
    # Keep the mutation bounded and preserve every metadata/refusal assertion.
    deadline = time.monotonic_ns() + 1_000_000_000
    while True:
        path.write_bytes(_document(cancel_timeout_ms=30001))
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        after = path.lstat()
        if after.st_ctime_ns != before.st_ctime_ns:
            break
        assert time.monotonic_ns() < deadline
    assert after.st_size == before.st_size
'''
assert text.count(old)==1
text=text.replace(old,new,1)
a=ast.parse(before.decode('utf-8')); b=ast.parse(text)
old_nodes={n.name:n for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
new_nodes={n.name:n for n in b.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
assert set(old_nodes)==set(new_nodes)
assert {k for k in old_nodes if ast.dump(old_nodes[k],include_attributes=False)!=ast.dump(new_nodes[k],include_attributes=False)}=={'_write_and_restore_mtime'}
old_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(old_nodes['_write_and_restore_mtime']) if isinstance(n,ast.Assert)]
new_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(new_nodes['_write_and_restore_mtime']) if isinstance(n,ast.Assert)]
assert all(value in new_asserts for value in old_asserts)
test.write_text(text,encoding='utf-8',newline='\n')
new_sha=hashlib.sha256(test.read_bytes()).hexdigest()
mf=repo/'src/trader_safebox/data/MANIFEST.toml'
old_mf=mf.read_text(encoding='utf-8')
failed_sha=hashlib.sha256(failed_candidate).hexdigest()
needle='path = "tests/safebox/attestd/test_transport_policy.py"\nkind = "FILE"\nsha256 = "'+failed_sha+'"'
assert old_mf.count(needle)==1
new_mf=old_mf.replace(needle,needle.replace(failed_sha,new_sha),1)
one=tomllib.loads(old_mf); two=tomllib.loads(new_mf)
assert len([(a,b) for a,b in zip(one['file'],two['file'],strict=True) if a!=b])==1
assert {k:v for k,v in one.items() if k!='file'}=={k:v for k,v in two.items() if k!='file'}
mf.write_text(new_mf,encoding='utf-8',newline='\n')
static=[]
for args in (('check','--no-cache'),('format','--check')):
    done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(test)],capture_output=True,text=True,encoding='utf-8',check=False)
    static.append({'args':args,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr})
    (evidence/'ctime-repair-static-v2.json').write_text(json.dumps(static,indent=2)+'\n',encoding='utf-8',newline='\n')
    if done.returncode:
        print(done.stdout,done.stderr)
        raise SystemExit(done.returncode)
handoff=repo/'docs/HANDOFF.md'
lines=handoff.read_text(encoding='utf-8').splitlines()
note=' SafeBoxRootctime fixture repairedONLYboundedactualwrites until kernel ctime advances (1sdeadline), samepayload/alloldassertions+otherASTheld, productionreader65696890unchanged. TestSHA'+new_sha+'; MFoneFILEhashonly. Original65ddRED+hostbannedsleepstaticfailure preserved; native repairUNRUN. NextONLYfailedRootcohort, no ordinary244/Image12replay.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 IMAGE transport policy and trusted startup budgets |'):
    i=next(i for i,l in enumerate(lines) if l.startswith(prefix))
    lines[i]=lines[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:'))
lines[i]='- 2026-10-30: شُغّل ثلاثة مساعدين داخل السادسة بملفات منفصلة. نجح244فحصًا و12شاهدRootللصورة؛ أُصلح توقيت شاهدSafeBoxالفاشل مع حفظ جميع تأكيداته، وفحص إصلاحه هو التالي. قبول المرحلة والنشر مفتوحان.'
handoff.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(evidence/'ctime-repair-proof.json').write_text(json.dumps({'old_test_sha256':hashlib.sha256(before).hexdigest(),'new_test_sha256':new_sha,'production_unchanged':True,'all_old_assertions_exact':True,'all_other_function_AST_exact':True,'only_mutation_retried_until_actual_ctime_changes':True,'deadline_ns':1000000000,'manifest_only_one_FILE_hash':True,'native_status':'UNRUN','host_sleep_static_failure_preserved':True},indent=2)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add',test.relative_to(repo).as_posix(),mf.relative_to(repo).as_posix(),'docs/HANDOFF.md'],['git','commit','-m','test(p6): bind custody mutation to an actual changed kernel timestamp'],['git','push','origin','claude/p6-attestd-runkinds']):
    subprocess.run(argv,cwd=repo,check=True)
