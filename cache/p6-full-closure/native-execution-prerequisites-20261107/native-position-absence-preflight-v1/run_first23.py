import ast, hashlib, json, subprocess, sys
from pathlib import Path
WORK=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
TARGET=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/absence-2e92f-20261107')
HELPER=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_native.py')
OUT=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\native-execution-prerequisites-20261107\\native-position-absence-preflight-v1')
LABEL='P5-POSITION-ABSENCE-MECHANICS23-2E92F-X86'
SELECTORS=['tests/unit/execution/test_ownership_supplier.py::test_position_absence_codec_distinguishes_projection_from_exchange_observation', 'tests/unit/execution/test_ownership_supplier.py::test_position_absence_codec_refuses_donated_exchange_or_foreign_facts', 'tests/unit/execution/test_ownership_supplier.py::test_position_absence_native_sql_pair_is_closed_data_not_adoption', 'tests/unit/execution/test_ownership_supplier.py::test_actual_terminal_filled_reservation_and_order_stop_locking_only_after_audited_close_flat', 'tests/unit/execution/test_ownership_supplier.py::test_ambiguous_or_active_closed_history_still_blocks_the_actual_intake_ownership_boundary', 'tests/unit/execution/test_ownership_supplier.py::test_consecutive_origins_preserve_prior_flat_proof_after_current_position_replacement', 'tests/unit/execution/test_ownership_supplier.py::test_actual_fresh_terminal_metadata_does_not_relock_closed_history_but_economic_changes_do', 'tests/unit/execution/test_ownership_supplier.py::test_ownership_history_projects_only_audit_rows_after_its_verified_head']
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK).decode('utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 return dict(head=git('rev-parse','HEAD'),index=git('write-tree'),status=git('status','--porcelain'),physical={p:sha(WORK/p) for p in git('ls-files').splitlines()},helper=sha(HELPER))
before=identity();assert before['head'].startswith('2e92f048b') and before['status']==''
manifest=json.loads((TARGET/'manifest.json').read_text(encoding='utf-8'));assert manifest['head']==before['head']
for selector in SELECTORS:
 path,name=selector.split('::');tree=ast.parse((TARGET/'source'/path).read_text(encoding='utf-8'));assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):assert 'request' not in n.args[0].value.replace(' ','').split(',')
proof=dict(state='RUNNING',before=before,selectors=SELECTORS,literal_cases=23,source=manifest['head'],target=str(TARGET),limits=['new absence DATA13 plus affected actual position history/reader10','row/history mechanics only; no Source pass/financial adoption/factory/phase acceptance; H1-H5 remains open'])
p=OUT/'FIRST23_OUTER_RESULT.json';assert not p.exists();p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
completed=subprocess.run([sys.executable,'-I','-B',str(HELPER),'pytest',str(TARGET),LABEL,'A',*SELECTORS],cwd=WORK,check=False)
after=identity();cids=subprocess.check_output(['docker','ps','-aq','--filter','label=trader.linux-gate.label='+LABEL],text=True).strip();inner=json.loads((TARGET/(LABEL+'-result.json')).read_text(encoding='utf-8'));held=before==after
proof.update(state='TERMINAL',helper_exit=completed.returncode,after=after,host_identity_held=held,owned_label_cids=cids,inner=inner,qualified=bool(held and not cids and inner.get('qualified') and inner['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':23}))
p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:proof[k] for k in ('state','helper_exit','host_identity_held','owned_label_cids','qualified')}),flush=True);raise SystemExit(0 if proof['qualified'] else 1)
