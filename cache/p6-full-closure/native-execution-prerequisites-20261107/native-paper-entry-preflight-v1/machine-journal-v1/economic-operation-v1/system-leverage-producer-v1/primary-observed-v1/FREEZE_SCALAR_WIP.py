from pathlib import Path
import ast,hashlib,json,subprocess,sys
q=Path(__file__).parent
files=['src/trader/sys/service/paper_financial_source.py','src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py','src/trader/adapters/paper/venue.py','src/trader/risk/native_paper.py','src/trader/sys/service/paper_runtime.py','src/trader/sys/service/paper_order_records.py','tests/unit/service/test_native_paper_primary_observed.py','tests/unit/service/test_native_paper_system_journal.py']
subprocess.run([sys.executable,'-m','ruff','format',*files],check=True)
before={f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files}
with (q/'STATICS_SCALAR9_GREEN.log').open('w',encoding='utf-8') as log:
 for args in [['ruff','check',*files],['ruff','format','--check',*files],['mypy',*files]]:
  result=subprocess.run([sys.executable,'-m',*args],capture_output=True,text=True,encoding='utf-8')
  log.write(json.dumps(args)+'\n'+result.stdout+result.stderr+'\nEXIT='+str(result.returncode)+'\n');log.flush()
  if result.returncode:raise SystemExit(result.returncode)
subprocess.run([sys.executable,str(q/'PROVE_SCALAR_SOURCE.py')],check=True)
assert before=={f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files}
proof=json.loads((q/'SCALAR_DECLARED_FUNCTION_INVERSES.json').read_text(encoding='utf-8'))
selectors=proof['new_test_selectors_ast_only']
plan=Path('C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md')
assert hashlib.sha256(plan.read_bytes()).hexdigest()=='d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
old=ast.parse(subprocess.check_output(['git','show','b707423af:src/trader/store/repos/paper_risk.py']).decode('utf-8'))
new=ast.parse(Path('src/trader/store/repos/paper_risk.py').read_text(encoding='utf-8'))
def annotations(tree):
 cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='PaperRiskEvent')
 return [ast.dump(n,include_attributes=False) for n in cls.body if isinstance(n,ast.AnnAssign)]
assert annotations(old)==annotations(new) and len(annotations(new))==18
assert subprocess.check_output(['git','diff','--name-only','b707423af','--','src/trader_domain']).strip()==b''
test_tree=ast.parse(Path(files[-2]).read_text(encoding='utf-8'));counts={}
for node in test_tree.body:
 if not isinstance(node,ast.FunctionDef) or not node.name.startswith('test_'):continue
 count=1
 for deco in node.decorator_list:
  if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':count*=len(ast.literal_eval(deco.args[1]))
 counts[node.name]=count
assert sum(counts.values())==12
p={
 'status':'SOURCE_IMPLEMENTATION_WIP_REVIEW_PENDING_NOT_READY',
 'owner':'UID /root/uid_peer_causal_repair SAME codex/p5-paper-system-journal',
 'base':'b707423af','source_checkpoint_historical':'2e2f91e0f263c7300c175d76d0c744afedc21a87',
 'effective_plan_sha256':hashlib.sha256(plan.read_bytes()).hexdigest(),
 'scope':'P5 AMENDMENT5 local PAPER only; original scalar OrderEvidence FULLs, actual Venue.events reception',
 'source_test_hashes':before,
 'source_old_functions':sum(x['old_function_count'] for x in proof['files'].values()),
 'source_changed_declared_inverses':sum(len(x['declared_inverses']) for x in proof['files'].values()),
 'all_other_old_functions_exact':True,
 'original_outer18_effects_max_length0':True,'all_Domain_bytes_unchanged':True,
 'statics':'Ruff/check+format+mypy9 GREEN; source/test hashes held',
 'pregate':'NOT RUN: Root written disposition requires coherent devunion9a + toolguard3271 inputs; no delta-base escape',
 'official_pregate_tool':'C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py',
 'official_pregate_tool_sha256':'89cf17391b5eeea56fe4048ea70eb0e6573f6a5931ac1d6677b5d24cafa6da3b',
 'test_functions':selectors,'case_expansion_ast':counts,'expected_cases':12,'native_component_cases':11,'MODEL_cases':1,
 'first_actual_selector':next(x for x in selectors if 'test_actual_manual_primary_new_' in x),
 'tests_native':'ALL UNRUN; Root queue only; no product imports/pytest/Docker by author',
 'earliest_operational_goal':'actual approved MANUAL -> setting -> PRIMARY TX1/TX2 -> economic FULL -> original received Venue NEW / original E2 ACKED -> scalar JOURNAL FULL -> truthful VERIFY debt -> actual sameSQLite paired-history reopen',
 'not_claimed':['operational FILL','new MARKET enrollment/advancement','effect receiver/PROTECT_FILL','nonempty S9/ACTIVE','default service wiring','currentPG','integrated review closure','native/whole-gates/merge/phase5-6 completion'],
 'known_debt':['actual native helper still old502 inputs until Root coherent9a union/full61 fixture/toolguard; no import/case proof','fault/drop/delay/observer-cancel cases remain OPEN','pre-economic-FULL rejected result conservatively UNKNOWN/SENT, no invented terminal','existing Source recovery501 bridge not consumed; actual pending effects remain nonempty/held'],
 'same_fix_lessons':['Core retains DATA only: full authoritative request/envelope remains exact in Source operation, actual machine/ENTRY origin and original Saved inputdigest; projected Core differs only envelope=None','Stored deliveries are not STREAM; actual original due/reception/yield/cursor CAS is mandatory','Authenticate defining holder/binding after each new await before callbacks/weak-map/data access','Venue NEW is mapped by original E2 to ACKED; no invented OrderState.NEW enum and no operational FILL claim'],
 'sync':'normal canonical sync LOCK_HELD; no override; Git pushes normal',
}
(q/'SCALAR_FROZEN_HANDOFF_WIP.json').write_text(json.dumps(p,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'statics':'GREEN9','old_functions':p['source_old_functions'],'inverses':p['source_changed_declared_inverses'],'expected_cases':12,'literal_selectors':len(selectors),'pregate':'HELD_ROOT_UNION'},indent=2))
