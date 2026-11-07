import ast, hashlib, json, subprocess, sys
from pathlib import Path
WORK=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
TARGET=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/census-048-20261107')
HELPER=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_native.py')
OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/recon-adoption-consumer-preflight/local-empty-census-v1/public-owner-constructor-v1')
LABEL='P5-NATIVE-CONSTRUCTOR4-048-X86'
SELECTORS=['tests/unit/service/test_native_recon_adoption.py::test_native_local_source_constructor_keeps_loop_live_while_original_writer_is_held','tests/unit/service/test_native_recon_adoption.py::test_native_local_source_refuses_donated_native_writer_callback_before_invocation','tests/unit/service/test_native_recon_adoption.py::test_native_local_source_reads_own_store_and_refuses_equal_reading_foreign_clock','tests/unit/recon/test_recon_fakebinance.py::test_native_unfilled_source_retains_first_fill_worker_and_never_claims_restoration']
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK).decode('utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 return dict(head=git('rev-parse','HEAD'),index=git('write-tree'),status=git('status','--porcelain'),physical={p:sha(WORK/p) for p in git('ls-files').splitlines()},helper=sha(HELPER))
before=identity();assert before['head'].startswith('048ef4b00') and before['status']==''
manifest=json.loads((TARGET/'manifest.json').read_text(encoding='utf-8'));assert manifest['head']==before['head']
for selector in SELECTORS:
 path,name=selector.split('::');tree=ast.parse((TARGET/'source'/path).read_text(encoding='utf-8'));assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):assert 'request' not in n.args[0].value.replace(' ','').split(',')
proof=dict(state='RUNNING',before=before,selectors=SELECTORS,literal_cases=4,source=manifest['head'],target=str(TARGET),limits=['first actual held Writer constructor1 +negative callback DATA1 +affected native sync1/owned1; no readiness or budget change','guard supplier passed1 excluded; all prior passes retained on own sources','no full factory/PAPER/phase acceptance'])
p=OUT/'CURRENT4_OUTER_RESULT.json';assert not p.exists();p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
completed=subprocess.run([sys.executable,'-I','-B',str(HELPER),'pytest',str(TARGET),LABEL,'A',*SELECTORS],cwd=WORK,check=False)
after=identity();cids=subprocess.check_output(['docker','ps','-aq','--filter','label=trader.linux-gate.label='+LABEL],text=True).strip();inner=json.loads((TARGET/(LABEL+'-result.json')).read_text(encoding='utf-8'));held=before==after
proof.update(state='TERMINAL',helper_exit=completed.returncode,after=after,host_identity_held=held,owned_label_cids=cids,inner=inner,qualified=bool(held and not cids and inner.get('qualified') and inner['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':4}))
p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:proof[k] for k in ('state','helper_exit','host_identity_held','owned_label_cids','qualified')}),flush=True);raise SystemExit(0 if proof['qualified'] else 1)
