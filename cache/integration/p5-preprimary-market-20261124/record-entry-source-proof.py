import ast,hashlib,json,subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-preprimary-market-20261124');base='2142b2accf02e46081875bbf1fc400ba758ae125';out=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-preprimary-market-20261124')
def prior(path):return subprocess.check_output(['git','show',base+':'+path],cwd=root)
def funcs(data):return {node.name:ast.dump(node,include_attributes=False) for node in ast.walk(ast.parse(data)) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
held={}
for path in ['src/trader/sys/service/paper_execution.py','tests/unit/service/test_native_paper_order_records.py','tests/unit/service/test_native_paper_system_journal.py','tests/unit/service/test_native_paper_market_delivery.py','src/trader/risk/paper_config.py','tests/architecture/test_tripwires.py']:
    data=(root/path).read_bytes();held[path]={'unchanged':data==prior(path),'sha256':hashlib.sha256(data).hexdigest()}
checks={}
for path,names in [('src/trader/risk/native_paper.py',['_entry_own_reservation','_entry_engines_unchanged','_entry_pools_hold']),('src/trader/risk/engine.py',['_due','_reread']),('src/trader/sys/service/paper_financial_source.py',['_check_flat_market_source','_check_unexposed_market_source','_check_settings_market_source','_new_market_operation'])]:
    old,new=funcs(prior(path)),funcs((root/path).read_bytes());checks.update({path+':'+name:old[name]==new[name] for name in names})
path='tests/unit/service/test_native_paper_market_refresh.py';old,new=funcs(prior(path)),funcs((root/path).read_bytes());tests={name:body==new.get(name) for name,body in old.items() if name.startswith('test_') or name in ['_actual_primary','_actual_never_primary_flat']};added=sorted(set(new)-set(old));head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
record={'source':head,'base':base,'scope':'offline read-only delta evidence; not a runtime authority or qualifying result','whole_files_held':held,'protected_functions_held':checks,'original_case_and_negative_bodies_held':tests,'added_functions':added,'observer_retired':not any(name in new for name in ['_original_retained_terms','_retained_term_data','test_actual_retained_entry_original_three_term_diagnostic'])}
(out/'entry-source-proof.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'source':head,'whole_files_held':all(row['unchanged'] for row in held.values()),'functions_held':all(checks.values()),'original_tests_held':all(tests.values()),'original_test_count':len(tests),'observer_retired':record['observer_retired'],'added_functions':added}))
