from pathlib import Path
import ast,hashlib,json,re,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-attestd-runkinds'; Q=R/'.cache/pr48-02c-v2'
assert not Q.exists(); Q.mkdir()
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
assert head=='02c902325daef3f90fe752dd4547706ad9b369e5'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
oldlog=R/'.claude/worktrees/wf_9d760673-d7e-3/.cache/linux-gate/f29-review-662da30-A/run-0001/pytest-A.log'
line=next(x for x in oldlog.read_text(encoding='utf-8').splitlines() if x.startswith('LINUX-GATE-RESULT '))
old=json.loads(line.removeprefix('LINUX-GATE-RESULT ')); failures=old['steps']['pytest-A']['report']['failures']
assert len(failures)==12
extra='tests/unit/scaffold/test_linux_gate.py::test_a_leg_gets_an_ext4_basetemp_volume_and_its_own_hypothesis_volume'
selectors=tuple(x['id'] for x in failures)+(extra,)
assert len(set(selectors))==13
for selector in selectors:
 file,name=selector.split('::'); tree=ast.parse((W/file).read_text(encoding='utf-8')); matches=[x for x in tree.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==name]; assert len(matches)==1,selector
 for node in ast.walk(tree):
  if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
   value=node.args[0] if node.args else next((x.value for x in node.keywords if x.arg=='argnames'),None)
   names=[x.strip() for x in value.value.split(',')] if isinstance(value,ast.Constant) and isinstance(value.value,str) else [x.value for x in value.elts if isinstance(x,ast.Constant)] if isinstance(value,(ast.Tuple,ast.List)) else []
   assert 'request' not in names
(Q/'SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8')
template=(R/'.cache/prot-adj5d6/runner.py').read_text(encoding='utf-8')
assert template.count('    assert tuple(selectors) == ')==1
template=re.sub(r'^    assert tuple\(selectors\) == .*$', '    assert tuple(selectors) == '+repr(selectors),template,count=1,flags=re.MULTILINE)
assert template.count("outcomes['passed']==15")==1
template=template.replace("outcomes['passed']==15","outcomes['passed']==14",1)
(Q/'runner.py').write_text(template,encoding='utf-8',newline='\n')
label='P6-PARENT150-FAILED12-PLUS-GATE2-02C-X86'
t=(R/'.cache/prot-adj5d6/caller.py').read_text(encoding='utf-8')
replacements={'WORK':repr(W),'HEAD':repr(head),'LABEL':repr(label),'SELECTORS':repr(selectors),'EXPECTED_SELECTORS':repr(selectors),'RUNNER_SHA':repr(hashlib.sha256((Q/'runner.py').read_bytes()).hexdigest())}
for key,value in replacements.items():
 value='Path('+repr(str(W))+')' if key=='WORK' else value
 pattern=r'^'+key+r'=.*$'; assert len(re.findall(pattern,t,flags=re.MULTILINE))==1,key
 t=re.sub(pattern,lambda _match:key+'='+value,t,count=1,flags=re.MULTILINE)
t=t.replace("'literal_test_cases':15","'literal_test_cases':14").replace("outcomes']['passed']==15","outcomes']['passed']==14")
t=t.replace("LABEL,'B',*SELECTORS","LABEL,'A',*SELECTORS").replace("get('pytest-B'","get('pytest-A'")
assert "'literal_test_cases':15" not in t and 'passed\']==15' not in t
(Q/'caller.py').write_text(t,encoding='utf-8',newline='\n')
for f in ['runner.py','caller.py']: ast.parse((Q/f).read_text(encoding='utf-8'))
subprocess.run(['C:/Python314/python.exe','-I','-B',str(Q/'runner.py'),'freeze',str(W),str(Q/'frozen-source')],cwd=R,check=True)
m=json.loads((Q/'frozen-source/manifest.json').read_text(encoding='utf-8'))
mismatches=[name for name,pin in m['files'].items() if hashlib.sha256((W/name).read_bytes()).hexdigest()!=pin]
(Q/'PREPARATION.json').write_text(json.dumps({'head':head,'label':label,'cases':14,'selectors':selectors,'original_failed12_source':'662da30e8fbb087c43c66397a34541409201cf23','oldraw_sha256':hashlib.sha256(oldlog.read_bytes()).hexdigest(),'physical_mismatches':mismatches,'full_git_files':m['file_count'],'zip':m['archive_sha256'],'caller_sha256':hashlib.sha256((Q/'caller.py').read_bytes()).hexdigest(),'runner_sha256':hashlib.sha256((Q/'runner.py').read_bytes()).hexdigest(),'native':'UNRUN','no_passing2975_replay':True},indent=2)+'\n',encoding='utf-8')
assert not mismatches,mismatches
print('READY native failed12 + changed timer2 only',head,m['file_count'])
