from pathlib import Path
import ast, hashlib, importlib.util, json, subprocess, sys
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; base=root/'.cache/p6-full-closure/installed-projection-v1'; out=base/'root-adoption'; out.mkdir(exist_ok=True)
assert not (out/'adoption.json').exists()
ready=json.loads((base/'source-e84d3a9f3f09108c-b954b7dce017e577/ready-static.json').read_text(encoding='utf-8'))
expected=ready['source']
for name,pin in expected.items(): assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==pin,name
sys.path.insert(0,str(repo))
from tests.architecture.rules.encoding import scan_encodings
before_findings=[]
corrected={}
for name in ('deploy/router/brain_startup_coordinator.py','src/trader/sys/service/brain_installation.py'):
 path=repo/name; raw=path.read_bytes(); text=raw.decode('utf-8'); (out/(path.name+'.worker-before')).write_bytes(raw)
 before_findings.extend([{'path':name,'detail':str(v)} for v in scan_encodings(ast.parse(text),name)])
 assert text.count('BOOT_ID.read_text(encoding="ascii")')==1
 new=text.replace('BOOT_ID.read_text(encoding="ascii")','BOOT_ID.read_text(encoding="utf-8")',1)
 oldtree=ast.parse(text); newtree=ast.parse(new)
 for n in ast.walk(oldtree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='BOOT_ID' and n.func.attr=='read_text':
   assert n.keywords[0].arg=='encoding' and isinstance(n.keywords[0].value,ast.Constant) and n.keywords[0].value.value=='ascii'; n.keywords[0].value.value='utf-8'
 assert ast.dump(oldtree,include_attributes=False)==ast.dump(newtree,include_attributes=False)
 assert not scan_encodings(newtree,name)
 path.write_text(new,encoding='utf-8',newline='\n'); corrected[name]=hashlib.sha256(path.read_bytes()).hexdigest()
assert len(before_findings)==2 and all('ENC-3' in row['detail'] for row in before_findings),before_findings
(out/'static-encoding-correction.json').write_text(json.dumps({'before_actual_project_scan':before_findings,'after':[],'only_boot_read_encoding_literal_changed':True,'canonical_ASCII_bytes_and_UUID_regex_unchanged':True,'corrected_sha256':corrected},indent=2)+'\n',encoding='utf-8',newline='\n')
docker=repo/'deploy/router/Dockerfile'; text=docker.read_text(encoding='utf-8'); old='COPY --chmod=0644 brain_startup.py brain_runtime_policy.py /usr/local/lib/trader-vps/'; assert text.count(old)==1; docker.write_text(text.replace(old,'COPY --chmod=0644 brain_startup.py brain_runtime_policy.py brain_startup_coordinator.py /usr/local/lib/trader-vps/',1),encoding='utf-8',newline='\n')
ignore=repo/'deploy/router/.dockerignore'; text=ignore.read_text(encoding='utf-8'); assert '!brain_startup_coordinator.py' not in text; ignore.write_text(text.replace('!brain_startup.py\n','!brain_startup.py\n!brain_startup_coordinator.py\n',1),encoding='utf-8',newline='\n')
tool=repo/'scripts/deploy/build_image_context.py'; text=tool.read_text(encoding='utf-8'); new=text.replace('    "brain_startup.py",\n','    "brain_startup.py",\n    "brain_startup_coordinator.py",\n',1); assert new!=text
for a,b in zip(ast.parse(text).body,ast.parse(new).body,strict=True):
 if isinstance(a,ast.AnnAssign) and isinstance(a.target,ast.Name) and a.target.id=='ROUTER_FILES': assert ast.literal_eval(b.value)==tuple(sorted((*ast.literal_eval(a.value),'brain_startup_coordinator.py')))
 else: assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
tool.write_text(new,encoding='utf-8',newline='\n')
test=repo/'tests/unit/deploy/test_entrypoint_static.py'; text=test.read_text(encoding='utf-8'); assert text.count('        "brain_startup.py",\n')==1; new=text.replace('        "brain_startup.py",\n','        "brain_startup.py",\n        "brain_startup_coordinator.py",\n',1)
for a,b in zip(ast.parse(text).body,ast.parse(new).body,strict=True):
 if isinstance(a,ast.FunctionDef) and a.name=='test_image_identities_groups_directory_modes_and_closed_build_context': continue
 assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
test.write_text(new,encoding='utf-8',newline='\n')
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 d=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,*expected,str(tool),str(test)],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':d.returncode,'stdout':d.stdout,'stderr':d.stderr}); (out/'root-glue-static.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert d.returncode==0,(d.stdout,d.stderr)
readme=repo/'deploy/router/README.md'; text=readme.read_text(encoding='utf-8'); marker='## Installed provider projection'; assert marker not in text
text+='\n'+marker+'\n\nIMAGE `brain_startup_coordinator.coordinate(release, selections)` requires explicit trusted model selections, actual VERSION/tree observations, the current verified release and the fixed writable shared mount `/run/trader-brain-installed`. It atomically publishes canonical `providers.json` as root:root 0444. Core `brain_installation.installed_specs(clock, max_age_ms=...)` requires the exact read-only mount, root file custody, freshness, actual matching kernel boot and time namespace. It changes only observed tree pins of supported specifications. The socket-only `/run/trader-brain` stays separate.\n\nThe RouterOS mount, P0 mapping/time namespace, actual model-selection producer and startup ordering/callers remain unqualified integration requirements. Packaged modules alone do not activate providers. The current closed build context has 17 router files plus four pinned ARM wheels, the SafeBox lock and inventory (23 files total).\n'
readme.write_text(text,encoding='utf-8',newline='\n')
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines(); note=' Adopted IMAGE/Core projection4 from worker e84/b954/tests b38/32c; ROOT actual project encoding scanner found2 ENC-3 boot-id reads before native, originalbytes/findings retained; onlyASCII->UTF8 read encoding literal repaired, UUID/canonicalASCII/otherAST exact. Newsource'+json.dumps(corrected,sort_keys=True)+'. Docker fixedCOPY+closedallowlist17routerfiles+oneexpectedtestentry; context23 requiresnewactualDATAqualification. Static GREEN; new43 ordinary/Root4cases8controls UNRUN. Live callers/modelproducer/realRO/P0 remainOPEN. Existing native7 source frozen de936/1941/ZIPe5ea unaffected by thislateradoption; firstarchitecture thennew/affected source cohort running75531.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel IMAGE installed-provider projection |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' '+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: حُفظت الآن تسليمات المسارات الثلاثة. مصدر الصورة وCore يقرأ بصمات فعلية محمية، وفحوصه الأولية هي التالية. فحص تسجيل الدخول والميثاق جارٍ، وإصلاح انتهاء الموافقة تحت المراجعة؛ لا إقفال كامل بعد.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(out/'adoption.json').write_text(json.dumps({'worker_source':expected,'root_corrected_source':corrected,'router_allowlist':17,'expected_context_files':23,'all_other_tool_AST_exact':True,'test_assertions_preserved':True,'native_status':'UNRUN'},indent=2)+'\n',encoding='utf-8',newline='\n')
paths=[*expected,docker.relative_to(repo).as_posix(),ignore.relative_to(repo).as_posix(),tool.relative_to(repo).as_posix(),test.relative_to(repo).as_posix(),readme.relative_to(repo).as_posix(),'docs/HANDOFF.md']
for a in (['git','add',*paths],['git','commit','-m','feat(p6): package protected observed provider installation projection'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
