import ast,hashlib,json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8');ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO');E=ROOT/'.cache/claude-85437152/takeover/codex-p5-20261031/e17-orders-size-slice-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=WT).decode().strip()
def run(*a):subprocess.run(a,cwd=WT,check=True)
assert git('branch','--show-current')=='codex/p5-e17-orders-read' and not git('status','--porcelain')
run('git','merge','--ff-only','origin/main')
assert sha(E/'READY.json')=='b422d8a6298817f01fbdd144502375234d4e3c6806cae79a874ce44298831e82'
r=json.loads((E/'READY.json').read_text(encoding='utf-8'))
for n,pin in r['input_pins'].items():assert sha(WT/n)==pin,n
for n,pin in r['proofs'].items():assert sha(E/n)==pin,n
for n,pin in r['source'].items():
    assert not (WT/n).exists() and sha(E/'files'/n)==pin,n
    tree=ast.parse((E/'files'/n).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
            v=ast.literal_eval(node.args[0]);assert 'request' not in ([s.strip() for s in v.split(',')] if isinstance(v,str) else v)
    (WT/n).write_bytes((E/'files'/n).read_bytes())
names=list(r['source']);run(str(ROOT/'.venv/Scripts/ruff.exe'),'check','--no-cache',*names);run(str(ROOT/'.venv/Scripts/ruff.exe'),'format','--check','--no-cache',*names);run(str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy','--strict','--cache-dir',str(E/'parent-adoption-mypy'),*names)
h=WT/'docs/HANDOFF.md';raw=h.read_bytes();t=raw.decode('utf-8');old=next(x for x in t.splitlines() if x.startswith('| P5 E17 orders read SIZE slice |'));new='| P5 E17 orders read SIZE slice | ROOT01a187fc / win-naji; codex/p5-e17-orders-read | Exactly three new files source3323/6ef7/testac9e ADOPTED from immutable READYb422/all13 readonly inputs held/currentmain statics3 GREEN. LIVE orders.list only on same actual core.db writer, integrity/bounds/timeout/framecap/no-write; every other read UNAVAILABLE. Final code+tests387 CORElines; original complete E17/f194/native13e49 retained for later slices. FIRST new17cases + concretely affected architecture then ARM/fullgate/SIZE/same integrated review/PR/merge NEXT, no full E17/service/nativepeer/phase acceptance. |';t=t.replace(old,new);assert h.read_bytes()==raw;h.write_bytes(t.encode('utf-8'))
run('git','add',*names,'docs/HANDOFF.md');run('git','diff','--cached','--check');num=git('diff','--cached','--numstat').splitlines();count=sum(int(v) for row in num for v in row.split('\t')[:2]);assert count<=400,(count,num)
run('git','commit','-m','feat(p5): read bounded verified LIVE orders from the existing Store owner');head=git('rev-parse','HEAD');run('git','push','origin','HEAD:codex/p5-e17-orders-read')
(E/'parent-adoption.json').write_text(json.dumps({'head':head,'final_changed_lines_including_HANDOFF':count,'source':r['source'],'all13_readonlypins_held':True,'statics':'Ruff/format/strictmypy3 GREEN on actual current-main config','native_executed':False,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'changed_lines_including_HANDOFF':count,'native_executed':False}))
