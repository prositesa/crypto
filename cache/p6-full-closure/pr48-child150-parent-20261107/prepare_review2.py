from pathlib import Path
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';Q=R/'.cache/pr48-review2-af8'
assert not Q.exists();Q.mkdir()
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip();assert head.startswith('af807218d')
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
selectors=('tests/unit/deploy/test_brain_version_startup.py::test_legacy_model_bound_version_and_public_callrun_stay_closed','tests/unit/deploy/test_brain_root_policy.py::test_login_does_not_require_an_auth_file_and_cannot_override_home')
def line(t,key,value):
 rows=t.splitlines(keepends=True);idx=[i for i,x in enumerate(rows) if x.startswith(key+'=')];assert len(idx)==1,key
 rows[idx[0]]=key+'='+value+'\n';return ''.join(rows)
t=(R/'.cache/pr48-02c-v2/runner.py').read_text(encoding='utf-8');rows=t.splitlines(keepends=True);idx=[i for i,x in enumerate(rows) if x.startswith('    assert tuple(selectors) == ')];assert len(idx)==1
rows[idx[0]]='    assert tuple(selectors) == '+repr(selectors)+'\n';t=''.join(rows)
assert t.count("outcomes['passed']==14")==1;t=t.replace("outcomes['passed']==14","outcomes['passed']==2",1)
(Q/'runner.py').write_text(t,encoding='utf-8',newline='\n')
t=(R/'.cache/pr48-02c-v2/caller.py').read_text(encoding='utf-8');label='P6-PARENT150-REVIEW2-AF8-X86'
for k,v in {'WORK':'Path('+repr(W.as_posix())+')','HEAD':repr(head),'LABEL':repr(label),'SELECTORS':repr(selectors),'EXPECTED_SELECTORS':repr(selectors),'RUNNER_SHA':repr(hashlib.sha256((Q/'runner.py').read_bytes()).hexdigest())}.items():t=line(t,k,v)
assert t.count("'literal_test_cases':14")==2 and t.count("report['outcomes']['passed']==14")==1
t=t.replace("'literal_test_cases':14","'literal_test_cases':2").replace("report['outcomes']['passed']==14","report['outcomes']['passed']==2")
(Q/'caller.py').write_text(t,encoding='utf-8',newline='\n');(Q/'SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8')
for f in ['runner.py','caller.py']:ast.parse((Q/f).read_text(encoding='utf-8'))
subprocess.run(['C:/Python314/python.exe','-I','-B',str(Q/'runner.py'),'freeze',str(W),str(Q/'frozen-source')],cwd=R,check=True)
m=json.loads((Q/'frozen-source/manifest.json').read_text(encoding='utf-8'));mismatch=[p for p,h in m['files'].items() if hashlib.sha256((W/p).read_bytes()).hexdigest()!=h];assert not mismatch,mismatch
for selector in selectors:
 f,n=selector.split('::');tree=ast.parse((Q/'frozen-source/source'/f).read_text(encoding='utf-8'));nodes=[x for x in tree.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==n];assert len(nodes)==1
 for node in ast.walk(tree):
  if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
   names=node.args[0] if node.args else next((x.value for x in node.keywords if x.arg=='argnames'),None)
   if isinstance(names,ast.Constant) and isinstance(names.value,str):assert 'request' not in [x.strip() for x in names.value.split(',')]
   if isinstance(names,(ast.List,ast.Tuple)):assert all(not isinstance(x,ast.Constant) or x.value!='request' for x in names.elts)
(Q/'PREPARATION.json').write_text(json.dumps({'head':head,'selectors':selectors,'literal_cases':2,'full_git_files':m['file_count'],'zip':m['archive_sha256'],'scope':'ONLY two changed refusal controls after single parent delta review; original14 preserved, no other12/scaffold replay','caller_sha256':hashlib.sha256((Q/'caller.py').read_bytes()).hexdigest(),'native':'UNRUN'},indent=2)+'\n',encoding='utf-8')
print('READY2',head,m['file_count'])
