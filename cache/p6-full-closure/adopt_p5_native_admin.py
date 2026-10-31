import ast,hashlib,json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/project-status-remaining-dd262f';E=ROOT/'.cache/claude-85437152/takeover/codex-p5-20261031/e17-native-admin-peer-v1'
def run(*a):subprocess.run(a,cwd=WT,check=True)
def git(*a):return subprocess.check_output(['git',*a],cwd=WT).decode().strip()
assert git('rev-parse','HEAD')=='8fcaa6822e1d477ad7699e4f974348bc4b048edf'
assert not git('status','--porcelain')
r=json.loads((E/'READY.json').read_text(encoding='utf-8'));v=json.loads((E/'wrapper-v2/READY.json').read_text(encoding='utf-8'))
assert hashlib.sha256((E/'READY.json').read_bytes()).hexdigest()=='d0cf7dda58166b7384cc8a27fb6dad35f3824efe3f52e2bd6d820e71f6a60334'
assert hashlib.sha256((E/'wrapper-v2/READY.json').read_bytes()).hexdigest()=='f4c3a343f4c76466070e60d118e277ba4365f69030867c49223f4df2ea0818f4'
for name,pin in r['readonly_base_pins'].items():assert hashlib.sha256((WT/name).read_bytes()).hexdigest()==pin,name
for name,pin in v['artifacts'].items():assert hashlib.sha256((E/'wrapper-v2'/name).read_bytes()).hexdigest()==pin,name
name='tests/unit/service/test_admin_native.py';p=WT/name;assert not p.exists()
raw=(E/'files'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==r['new_source'][name]
tree=ast.parse(raw.decode('utf-8'));assert any(isinstance(n,ast.FunctionDef) and n.name=='_native_admin_control' for n in tree.body)
assert not any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in ast.walk(tree))
p.write_bytes(raw)
run(str(ROOT/'.venv/Scripts/ruff.exe'),'check',name)
run(str(ROOT/'.venv/Scripts/ruff.exe'),'format','--check',name)
run(str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy','--strict','--cache-dir',str(E/'parent-adoption-mypy'),name)
h=WT/'docs/HANDOFF.md';oldraw=h.read_bytes();text=oldraw.decode('utf-8')
old=next(x for x in text.splitlines() if x.startswith('| P5 E17 actual native admin peers |'))
new='| P5 E17 actual native admin peers | ROOT01a187fc / win-naji; existing claim565545/author completed | Sole new native control source fdfd589f ADOPTED after immutable source READYd0cf/wrapper-v2f4c3/all nine readonly pins exact and current-main Audit76 integration8fcaa. Actual-main scoped Ruff/format/strictmypy GREEN. Four real role children, six actual filesystem requests, no broker/product expansion or ordinarypytest claim. NEXT PURE freeze/binding then FIRST native Core1001/Portal1002; nativeARM/SIZE/finalgates/same integratedreview/PR/full E17 OPEN. |'
text=text.replace(old,new);assert h.read_bytes()==oldraw;h.write_bytes(text.encode('utf-8'))
run('git','add',name,'docs/HANDOFF.md');run('git','diff','--cached','--check');run('git','commit','-m','test(p5): witness native admin peers on the same Store writer')
head=git('rev-parse','HEAD');run('git','push','origin','HEAD:codex/p5-e17-admin-reads')
(E/'parent-adoption.json').write_text(json.dumps({'head':head,'source_sha256':hashlib.sha256(raw).hexdigest(),'readonly_nine_held':True,'statics':'Ruff format strict mypy GREEN on current main config','native_executed':False,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'native_executed':False}))
