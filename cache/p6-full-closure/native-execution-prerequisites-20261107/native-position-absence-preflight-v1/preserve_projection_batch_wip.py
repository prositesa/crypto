import ast,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');C=Path(__file__).parent
paths=['src/trader/sys/service/recon_runtime.py','src/trader/store/repos/risk_publication.py','tests/unit/service/test_native_recon_adoption.py']
old_text=subprocess.check_output(['git','show','HEAD:'+paths[1]],cwd=W).decode('utf-8');old=ast.parse(old_text);new=ast.parse((W/paths[1]).read_text(encoding='utf-8'))
old_class=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='RiskPublicationRepository');new_class=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='RiskPublicationRepository')
new_nodes={n.name:ast.dump(n,include_attributes=False) for n in new_class.body if isinstance(n,ast.FunctionDef)}
for n in old_class.body:
 if isinstance(n,ast.FunctionDef) and n.name!='complete_reconciliation_pending':
  assert new_nodes[n.name]==ast.dump(n,include_attributes=False),n.name
old_method=next(n for n in old_class.body if isinstance(n,ast.FunctionDef) and n.name=='complete_reconciliation_pending')
(C/'complete_reconciliation_pending_before_batch.py').write_text(ast.get_source_segment(old_text,old_method)+'\n',encoding='utf-8')
test_before=ast.parse(subprocess.check_output(['git','show','HEAD:'+paths[2]],cwd=W).decode('utf-8'));test_after=ast.parse((W/paths[2]).read_text(encoding='utf-8'));test_nodes={n.name:ast.dump(n,include_attributes=False) for n in test_after.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
for n in test_before.body:
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
  assert test_nodes[n.name]==ast.dump(n,include_attributes=False),n.name
selectors=[paths[2]+'::'+n for n in ['test_native_pass_retains_account_predecessor_before_remote_read_awaits','test_native_async_observation_leaves_service_loop_live_while_writer_is_held','test_native_pass_capture_refuses_local_and_read_data_without_actual_owned_observation','test_native_source_refuses_replaced_projection_preparation_before_callback','test_native_projection_capture_refuses_missing_actual_projection_without_conversion']]
for s in selectors: assert s.split('::')[1] in test_nodes
q={'status':'SOURCE_WIP_NOT_READY','files':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'statics':'Ruff/format/strict mypy3 PASS','old_risk_methods_except_complete_reconciliation_pending_exact':True,'all_old_test_nodes_exact':True,'source_selectors':selectors,'source_cases':6,'native':'UNRUN','financial_batch_native':'UNRUN; no original native RED invented','limits':['Strong once-only native projection conversion is retained DATA, not commit/account authority','Actual full publisher and physical successful/current completion required before retained_facts/account.update','Financial companion preserves original per-step math/canonical-parent/ledger-only checks, validates physical final ledger once; original _lifecycle_pending exact','E11 genuine QUERY OMS producer remains separate claimed prerequisite']}
(C/'PROJECTION_AND_BATCH_WIP_PROOF.json').write_text(json.dumps(q,indent=2)+'\n',encoding='utf-8')
h=W/'docs/HANDOFF.md';s=h.read_text(encoding='utf-8');a=s.index('P6 is RUNNING, NOT READY. The captured native local observation');b=s.index('\n\n',a);prior=s[a:b];retained=prior[prior.index('P6 Source provenance FIRST2'):]
s=s[:a]+'P6 is RUNNING, NOT READY. Actual Source now retains the once-only native projection result/facts/positions strongly in its captured pass, with exact NativeBinanceProjection methods/result/task/read/Store/financial/Clock checks and original pure account projection. It does not publish the account or call facts twice. Actual account predecessors are captured before remote awaits and replacement/withdrawal refuses. New4 source negatives plus affected2 are UNRUN; static3 and old test-node preservation pass. The financial batch companion preserves original pure event/parent/ledger-only/revision checks and validates the actual materialized ledger at final batch, rather than against historical intermediate ledgers; original _lifecycle_pending remains exact. This unconsumed batch remedy has no invented native RED/PASS and awaits E11 genuine QUERY producer controls. Full physical captured-pass publication/Guard/financial/account success remains unfinished. Next: ordinary released GuardGroup integration, authenticate all actual scopes/owners, then complete genuine query/full publisher. Evidence: native-position-absence-preflight-v1/PROJECTION_AND_BATCH_WIP_PROOF.json. '+retained+s[b:]
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('| E13/E17 native reconciliation runtime |'):
  lines[i]='| E13/E17 native reconciliation runtime | P6 / p6_parent_failure_cleanup / win-naji | RUNNING, NOT READY. Absence23/Source2 qualified. Actual account/prepared-projection retention and financial batch source authored/static3 PASS; source6 and batch integration UNRUN. Full publisher/Guard/integrated acceptance remain open. |'
 elif line.startswith('- P6 absence23/Source2 remain qualified.'):
  lines[i]='- P6 absence23/Source2 remain bounded qualified. Native projection/account-predecessor retention and final-batch financial source authored/static3 PASS, native UNRUN. Continue actual complete publisher and released GuardGroup union.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8');print(json.dumps({'status':q['status'],'source_cases':6}))
