import ast,hashlib,json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8');ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-native-validation/CRYPTO');E=ROOT/'.cache/p6-full-closure/arm-cold-risk-diagnostic-20261101';V=E/'v2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=WT).decode().strip()
def run(*a):subprocess.run(a,cwd=WT,check=True)
assert git('branch','--show-current')=='codex/p5-arm-risk-diagnostic' and not git('status','--porcelain')
run('git','merge','--ff-only','origin/main')
assert sha(V/'READY.json')=='3b3c83516762dcbb7d276b82712f5867b298bdf71f590f44e058cd40f3aa3cf5'
r=json.loads((V/'READY.json').read_text(encoding='utf-8'));inputs=json.loads((V/'source-inputs.json').read_text(encoding='utf-8'))
for group in ('main_inputs','additional_import_owner_pin'):
    for name,pin in inputs[group].items():assert sha(WT/name)==pin,name
for name,pin in r['proofs'].items():assert sha(V/name)==pin,name
name='tests/probes/test_public_risk_arm.py';p=WT/name;assert not p.exists() and sha(V/'files'/name)==r['source'][name]
raw=(V/'files'/name).read_bytes();tree=ast.parse(raw.decode('utf-8'));selector=json.loads((V/'selectors.json').read_text(encoding='utf-8'));node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==selector['selector'].split('::')[1]);assert hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()==selector['AST_sha256']
assert len(raw.decode('utf-8').splitlines())==390
p.write_bytes(raw);run(str(ROOT/'.venv/Scripts/ruff.exe'),'check','--no-cache',name);run(str(ROOT/'.venv/Scripts/ruff.exe'),'format','--check','--no-cache',name);run(str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy','--strict','--cache-dir',str(V/'parent-mypy'),name)
h=WT/'docs/HANDOFF.md';hr=h.read_bytes();t=hr.decode('utf-8');old=next(x for x in t.splitlines() if x.startswith('| P5 native ARM public-risk failure diagnostic |'));new='| P5 native ARM public-risk failure diagnostic | ROOT01a187fc / win-naji; codex/p5-arm-risk-diagnostic | One NEW explicit ARMprobe source36ad226b/390lines ADOPTED READYv2 3b3c afterall11 readonly nativeR12/L0 inputs held and parent Ruff/format/strictmypy GREEN. Actual factories/collector/packet/genuineL0 used with explicitly nondefault observational DI; presence/ages/maxages/bootstrap/read/StageA timing only, no rawinputs/credentials or wait10/limits/assert0 change. NEXT frozen source and ONE official ARM probes selector. Diagnostic facts alone cannot resolve original twice-failed cold check or upgrade original434passes/PR77/phase. |';t=t.replace(old,new);assert h.read_bytes()==hr;h.write_bytes(t.encode('utf-8'))
run('git','add',name,'docs/HANDOFF.md');run('git','diff','--cached','--check');rows=git('diff','--cached','--numstat').splitlines();count=sum(int(v) for row in rows for v in row.split('\t')[:2]);assert count<=400,(count,rows)
run('git','commit','-m','test(p5): capture native ARM cold-risk input ages without changing limits');head=git('rev-parse','HEAD');run('git','push','origin','HEAD:codex/p5-arm-risk-diagnostic')
(V/'parent-adoption.json').write_text(json.dumps({'head':head,'source_sha256':sha(p),'all11_input_pins_held':True,'scoped_Ruff_format_strictmypy':'GREEN','final_changed_lines_including_HANDOFF':count,'native_executed':False,'original_failure_resolved':False,'phase_closed':False},indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':head,'CORE_changed_lines':count,'native_executed':False}))
