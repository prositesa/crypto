import ast, hashlib, json, subprocess, sys
from pathlib import Path
WORK=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
TARGET=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/scoped-26f-20261107')
HELPER=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/frozen_native.py')
OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/recon-adoption-consumer-preflight/native-actor-registry-v1/scoped-repairs-v1')
LABEL='P5-SCOPED-INPUTS13-26F-X86'
SELECTORS=['tests/unit/recon/test_recon_fakebinance.py::test_actual_native_scoped_repairs_keep_global_order_and_one_venue_lifetime','tests/unit/service/test_order_records.py::test_actual_native_market_plan_origin_reaches_same_tx1_and_keeps_original_reference']+[f'tests/architecture/test_tripwires.py::{x}' for x in ['test_no_host_clock_read_outside_the_clock_module','test_every_text_open_and_decode_names_utf8','test_no_float_in_a_money_field','test_step_1b_scope_law_holds_in_src','test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach','test_no_import_time_side_effect_and_no_mutable_global_in_src','test_no_code_rule_is_silenced_with_noqa_in_src']]+['tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract']
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK).decode('utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 return dict(head=git('rev-parse','HEAD'),index=git('write-tree'),status=git('status','--porcelain'),physical={p:sha(WORK/p) for p in git('ls-files').splitlines()},helper=sha(HELPER))
before=identity();assert before['head'].startswith('26f2a784c') and before['status']==''
manifest=json.loads((TARGET/'manifest.json').read_text(encoding='utf-8'));assert manifest['head']==before['head']
for selector in SELECTORS:
 path,name=selector.split('::');tree=ast.parse((TARGET/'source'/path).read_text(encoding='utf-8'));assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str):assert 'request' not in n.args[0].value.replace(' ','').split(',')
proof=dict(state='RUNNING',before=before,selectors=SELECTORS,literal_cases=13,source=manifest['head'],target=str(TARGET),limits=['new scoped4 + failed bridge1 + affected source architecture8','no old successful13 replay','no full factory/PAPER/phase acceptance'])
p=OUT/'CURRENT13_OUTER_RESULT.json';assert not p.exists();p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
completed=subprocess.run([sys.executable,'-I','-B',str(HELPER),'pytest',str(TARGET),LABEL,'A',*SELECTORS],cwd=WORK,check=False)
after=identity();cids=subprocess.check_output(['docker','ps','-aq','--filter','label=trader.linux-gate.label='+LABEL],text=True).strip();inner=json.loads((TARGET/(LABEL+'-result.json')).read_text(encoding='utf-8'));held=before==after
proof.update(state='TERMINAL',helper_exit=completed.returncode,after=after,host_identity_held=held,owned_label_cids=cids,inner=inner,qualified=bool(held and not cids and inner.get('qualified') and inner['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':13}))
p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:proof[k] for k in ('state','helper_exit','host_identity_held','owned_label_cids','qualified')}),flush=True);raise SystemExit(0 if proof['qualified'] else 1)
