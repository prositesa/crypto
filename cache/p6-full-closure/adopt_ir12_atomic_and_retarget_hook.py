from pathlib import Path
import ast, hashlib, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; e=root/'.cache/p6-full-closure/installed-projection-v1/ir12-repair-30b08e17f/root-adoption'; e.mkdir()
pins={'deploy/router/brain_startup_coordinator.py':'82509a1738ae17ea1f45d9c9622cacf663e131fd3fbddacbb031db8b7fae029f','deploy/router/brain_runtime_policy.py':'965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59'}
for name,pin in pins.items(): assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==pin,name
note='IR12 atomic SOURCE2 adopted82509a17/965ec580 after actualRoot2FAIL4PASS941e. Same protected dirFD libc.renameat2 RENAME_NOREPLACE initialpublish, no link window/plainreplace/fallback/newdep/cap/foreigncleanup. Existing legacy2aliases stayHELD, no migration deletion claimed. Originalotherfunctions/readers/custody/schema/refresh guards exact; onlynewnativeadapter +coordinator initialbranch/runtime_absent. StaticGREEN, native6repairUNRUN next. ROOT claims TEST-ONLY old policy _native_atomic scheduling hook retarget from os.link to actual owner._rename_new before running affectedoldnativeatomic controls; originalpayload/assertions unchanged, no dummyproductionos.link call. Othernew6crashtests byteexact. ActualIR09/10repair B34PASS/raw3f7854f8/source40a/ZIP928a andIR11repair B18PASS/raw5914561d/source1e640/ZIPb663; allsourceZIPimageheld, originalREDsretained. Same reviewfa2b IR01-11/userinfo CLOSED, IR12OPEN; full6OPEN, notmerge-ready. Read-onlytrader-testinventory confirmsLinux5.6.3/aarch64, notP0/testacceptance.'
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines()
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel IMAGE installed-provider projection |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' '+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: نجحت إصلاحات تسجيل الدخول والميثاق34حالة، وإصلاح أسماء الإصدار18حالة. حُفظ إصلاح النشر الذري، وفحصه الأصلي ذو الحالات الست هو التالي. المراجعة تغلق الفجوات المثبتة فقط؛ المرحلة والنشر الكامل ما زالا مفتوحين.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add',*pins,'docs/HANDOFF.md'],['git','commit','-m','fix(p6): publish protected startup files with atomic no-replace rename'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
test=repo/'tests/unit/deploy/test_brain_runtime_policy.py'; old=test.read_text(encoding='utf-8'); assert hashlib.sha256(test.read_bytes()).hexdigest()=='a802cc40093db9646730877e709290b07d3861a6941e9daab42fbf89301ec405'; (e/'policy-test-old-link-hook.py').write_text(old,encoding='utf-8',newline='\n')
new=old.replace('    original_link = os.link\n','    original_rename = policy._rename_new\n',1)
new=new.replace('    def insert_winner(src: object, dst: object, **kwargs: object) -> None:\n','    def insert_winner(directory: int, name: str) -> None:\n',1)
new=new.replace('        original_link(src, dst, **kwargs)  # type: ignore[arg-type]  # Real no-replace syscall.\n','        original_rename(directory, name)  # Real no-replace syscall.\n',1)
assert new.count('        scheduled.setattr(os, "link", insert_winner)')==2
new=new.replace('        scheduled.setattr(os, "link", insert_winner)','        scheduled.setattr(policy, "_rename_new", insert_winner)')
a={n.name:n for n in ast.parse(old).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}; b={n.name:n for n in ast.parse(new).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert set(a)==set(b) and {k for k in a if ast.dump(a[k])!=ast.dump(b[k])}=={'_native_atomic'}
for node_type in (ast.Assert,):
 old_nodes=[ast.dump(n) for n in ast.walk(a['_native_atomic']) if isinstance(n,node_type)]; new_nodes=[ast.dump(n) for n in ast.walk(b['_native_atomic']) if isinstance(n,node_type)]; assert old_nodes==new_nodes
test.write_text(new,encoding='utf-8',newline='\n'); checks=[]
for args in (('check','--no-cache'),('format','--check')):
 done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(test)],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr}); (e/'hook-static.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert done.returncode==0,(done.stdout,done.stderr)
lines=h.read_text(encoding='utf-8').splitlines()
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel IMAGE installed-provider projection |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' Oldatomic test hook now targetsactualrename_noreplace boundary; allassertions/payloads/allother23functions unchanged. TestSHA'+hashlib.sha256(test.read_bytes()).hexdigest()+'. Firstnew6crashrepair thenonlygenuinelyaffectedoldpublicationcontrols; no whole35/43replay.'+(' |' if prefix.startswith('|') else '')
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(e/'adoption.json').write_text(json.dumps({'source':pins,'policy_test_sha256':hashlib.sha256(test.read_bytes()).hexdigest(),'only_old_atomic_scheduling_hook_changed':True,'all_assertions_exact':True,'all_other_test_function_AST_exact':True,'native_repair':'UNRUN','IR09_IR10_actual34':'3f7854f8deaafe68bbfcea477dc7645f5511526d67fdf3c8979efd906dffbae4','IR11_actual18':'5914561d8b1af48072d8dd78a331140285492e3767f6e1a3960baf208c10ab94'},indent=2)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','tests/unit/deploy/test_brain_runtime_policy.py','docs/HANDOFF.md'],['git','commit','-m','test(p6): schedule concurrent publication at the actual no-replace boundary'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
