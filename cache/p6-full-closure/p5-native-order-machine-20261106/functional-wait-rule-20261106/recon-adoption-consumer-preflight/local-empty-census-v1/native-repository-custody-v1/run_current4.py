import ast, hashlib, json, subprocess, sys
from pathlib import Path
WORK=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
TARGET=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/census-40d-20261107')
HELPER=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_native.py')
OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/recon-adoption-consumer-preflight/local-empty-census-v1/native-repository-custody-v1')
LABEL='P5-NATIVE-REPOSITORY-CUSTODY4-40D-X86'
SELECTORS=['tests/unit/service/test_native_recon_adoption.py::test_native_local_source_refuses_replaced_store_data_callback_before_invocation','tests/unit/service/test_native_recon_adoption.py::test_native_local_source_reads_own_store_and_refuses_equal_reading_foreign_clock','tests/unit/recon/test_recon_fakebinance.py::test_native_unfilled_source_retains_first_fill_worker_and_never_claims_restoration']
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK).decode('utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 return dict(head=git('rev-parse','HEAD'),index=git('write-tree'),status=git('status','--porcelain'),physical={p:sha(WORK/p) for p in git('ls-files').splitlines()},helper=sha(HELPER))
before=identity();assert before['head'].startswith('40ddcbf9d') and before['status']==''
manifest=json.loads((TARGET/'manifest.json').read_text(encoding='utf-8'));assert manifest['head']==before['head']
for selector in SELECTORS:
 path,name=selector.split('::');tree=ast.parse((TARGET/'source'/path).read_text(encoding='utf-8'));assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):assert 'request' not in n.args[0].value.replace(' ','').split(',')
tree=ast.parse((TARGET/'source/tests/unit/service/test_native_recon_adoption.py').read_text(encoding='utf-8')); case=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_native_local_source_refuses_replaced_store_data_callback_before_invocation'); deco=case.decorator_list; assert len(deco)==1 and isinstance(deco[0],ast.Call); assert ast.literal_eval(deco[0].args[0])=='operation_name' and ast.literal_eval(deco[0].args[1])==['inventory','_local_census_owned'] and not deco[0].keywords
proof=dict(state='RUNNING',before=before,selectors=SELECTORS,literal_cases=4,source=manifest['head'],target=str(TARGET),limits=['first negative DATA callback2 plus affected actual sync reader1 and owned reader1; no restored/empty authority','guard supplier passed1 excluded; all prior passes retained on own sources','no full factory/PAPER/phase acceptance'])
p=OUT/'CURRENT4_OUTER_RESULT.json';assert not p.exists();p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
completed=subprocess.run([sys.executable,'-I','-B',str(HELPER),'pytest',str(TARGET),LABEL,'A',*SELECTORS],cwd=WORK,check=False)
after=identity();cids=subprocess.check_output(['docker','ps','-aq','--filter','label=trader.linux-gate.label='+LABEL],text=True).strip();inner=json.loads((TARGET/(LABEL+'-result.json')).read_text(encoding='utf-8'));held=before==after
proof.update(state='TERMINAL',helper_exit=completed.returncode,after=after,host_identity_held=held,owned_label_cids=cids,inner=inner,qualified=bool(held and not cids and inner.get('qualified') and inner['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':4}))
p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:proof[k] for k in ('state','helper_exit','host_identity_held','owned_label_cids','qualified')}),flush=True);raise SystemExit(0 if proof['qualified'] else 1)
