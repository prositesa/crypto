import ast, hashlib, json, subprocess, sys
from pathlib import Path
WORK=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
TARGET=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/scoped-93d-20261107')
HELPER=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_native.py')
OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/recon-adoption-consumer-preflight/native-actor-registry-v1/scoped-repairs-boundary-v2')
LABEL='P5-SCOPED-BOUNDARY6-93D-X86'
SELECTORS=['tests/unit/recon/test_recon_fakebinance.py::test_actual_native_scoped_repairs_keep_global_order_and_one_venue_lifetime','tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract']
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK).decode('utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 return dict(head=git('rev-parse','HEAD'),index=git('write-tree'),status=git('status','--porcelain'),physical={p:sha(WORK/p) for p in git('ls-files').splitlines()},helper=sha(HELPER))
before=identity();assert before['head'].startswith('93d17f3f0') and before['status']==''
manifest=json.loads((TARGET/'manifest.json').read_text(encoding='utf-8'));assert manifest['head']==before['head']
for selector in SELECTORS:
 path,name=selector.split('::');tree=ast.parse((TARGET/'source'/path).read_text(encoding='utf-8'));assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):assert 'request' not in n.args[0].value.replace(' ','').split(',')
node=next(n for n in ast.parse((TARGET/'source/tests/unit/recon/test_recon_fakebinance.py').read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_native_scoped_repairs_keep_global_order_and_one_venue_lifetime')
param=next(d for d in node.decorator_list if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize')
assert isinstance(param.args[0],ast.Constant) and param.args[0].value=='mode' and isinstance(param.args[1],ast.List) and not param.keywords
assert [e.value for e in param.args[1].elts if isinstance(e,ast.Constant)]==['order','replaced-clock','frozen-scope','source-map','service-custody']
proof=dict(state='RUNNING',before=before,selectors=SELECTORS,literal_cases=6,source=manifest['head'],target=str(TARGET),limits=['failed order/import + genuinely changed native service binder4 +new service-custody1','genuine origin and seven source scanners excluded','no full factory/PAPER/phase acceptance'])
p=OUT/'CURRENT6_OUTER_RESULT.json';assert not p.exists();p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
completed=subprocess.run([sys.executable,'-I','-B',str(HELPER),'pytest',str(TARGET),LABEL,'A',*SELECTORS],cwd=WORK,check=False)
after=identity();cids=subprocess.check_output(['docker','ps','-aq','--filter','label=trader.linux-gate.label='+LABEL],text=True).strip();inner=json.loads((TARGET/(LABEL+'-result.json')).read_text(encoding='utf-8'));held=before==after
proof.update(state='TERMINAL',helper_exit=completed.returncode,after=after,host_identity_held=held,owned_label_cids=cids,inner=inner,qualified=bool(held and not cids and inner.get('qualified') and inner['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':6}))
p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:proof[k] for k in ('state','helper_exit','host_identity_held','owned_label_cids','qualified')}),flush=True);raise SystemExit(0 if proof['qualified'] else 1)
