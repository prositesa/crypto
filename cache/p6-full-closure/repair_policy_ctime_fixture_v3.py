from pathlib import Path
import ast, hashlib, json, subprocess, tomllib
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; e=root/'.cache/p6-full-closure/runtime-transport-policy-v1'
p=repo/'tests/safebox/attestd/test_transport_policy.py'; current=p.read_bytes(); original=(e/'failed-ctime-fixture-before.py').read_bytes()
assert b'time.monotonic_ns()' in current
(e/'failed-ctime-fixture-clock-static.py').write_bytes(current)
(e/'ctime-repair-static-clock-failure.json').write_bytes((e/'ctime-repair-static-v2.json').read_bytes())
text=current.decode('utf-8').replace('import time\n','').replace('from trader_safebox.attestd import transport_policy as owner\n','from trader_safebox.attestd import transport_policy as owner\nfrom trader_safebox.vault.clock import SystemClock\n').replace('    deadline = time.monotonic_ns() + 1_000_000_000','    clock = SystemClock()\n    deadline = clock.monotonic_ns() + 1_000_000_000').replace('assert time.monotonic_ns() < deadline','assert clock.monotonic_ns() < deadline')
old={n.name:n for n in ast.parse(original.decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}; new={n.name:n for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert set(old)==set(new) and {k for k in old if ast.dump(old[k])!=ast.dump(new[k])}=={'_write_and_restore_mtime'}
assert all(ast.dump(n) in [ast.dump(q) for q in ast.walk(new['_write_and_restore_mtime']) if isinstance(q,ast.Assert)] for n in ast.walk(old['_write_and_restore_mtime']) if isinstance(n,ast.Assert))
p.write_text(text,encoding='utf-8',newline='\n'); pin=hashlib.sha256(p.read_bytes()).hexdigest()
mf=repo/'src/trader_safebox/data/MANIFEST.toml'; before=mf.read_text(encoding='utf-8'); oldpin=hashlib.sha256(current).hexdigest(); assert before.count(oldpin)==1
after=before.replace(oldpin,pin,1); a=tomllib.loads(before); b=tomllib.loads(after); assert sum(x!=y for x,y in zip(a['file'],b['file'],strict=True))==1
mf.write_text(after,encoding='utf-8',newline='\n')
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 d=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(p)],capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':d.returncode,'stdout':d.stdout,'stderr':d.stderr}); (e/'ctime-repair-static-final.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert d.returncode==0,(d.stdout,d.stderr)
note=' SafeBoxctimefixture source-onlyrepair uses existingSafeBoxSystemClock +boundedactualwrites untilactualkernelctimeadvances (1sdeadline); samepayload/alloldassertions/allotherfunctionASTheld, productionreader65696890unchanged. TestSHA'+pin+'; MFoneFILEhashonly. Original65ddRED+bothhoststaticfailures retained; nativeRootrepairUNRUNnext/no244orImage12replay.'
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines()
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 IMAGE transport policy and trusted startup budgets |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: شُغّل ثلاثة مساعدين داخل السادسة بملفات منفصلة. نجح244فحصًا و12شاهدRootللصورة؛ أُصلح توقيت شاهدSafeBoxالفاشل مع حفظ جميع تأكيداته، وفحص إصلاحه هو التالي. قبول المرحلة والنشر مفتوحان.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(e/'ctime-repair-proof.json').write_text(json.dumps({'old_test_sha256':hashlib.sha256(original).hexdigest(),'new_test_sha256':pin,'production_unchanged':True,'all_old_assertions_exact':True,'all_other_function_AST_exact':True,'existing_native_SafeBox_SystemClock':True,'one_manifest_FILE_hash_changed':True,'native_status':'UNRUN','both_host_static_failures_preserved':True},indent=2)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add',p.relative_to(repo).as_posix(),mf.relative_to(repo).as_posix(),'docs/HANDOFF.md'],['git','commit','-m','test(p6): bind custody mutation to an actual changed kernel timestamp'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(argv,cwd=repo,check=True)
