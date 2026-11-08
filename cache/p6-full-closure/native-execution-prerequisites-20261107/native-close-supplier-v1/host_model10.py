import ast,hashlib,importlib.util,json,subprocess,sys
from pathlib import Path
WT=Path('C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-native-order-machine');Q=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\native-execution-prerequisites-20261107\\native-close-supplier-v1');SELECTORS=('tests/unit/execution/test_native_trade_close.py::test_original_close_fsm_composes_model_data_without_reacquiring_cover[neutral]', 'tests/unit/execution/test_native_trade_close.py::test_original_close_fsm_composes_model_data_without_reacquiring_cover[single]', 'tests/unit/execution/test_native_trade_close.py::test_original_close_fsm_composes_model_data_without_reacquiring_cover[group]', 'tests/unit/execution/test_native_trade_close.py::test_original_close_fsm_composes_model_data_without_reacquiring_cover[chain]', 'tests/unit/execution/test_native_trade_close.py::test_unverified_close_data_keeps_original_cover_and_owned_lock[missing_row]', 'tests/unit/execution/test_native_trade_close.py::test_unverified_close_data_keeps_original_cover_and_owned_lock[ledger_donation]', 'tests/unit/execution/test_native_trade_close.py::test_unverified_close_data_keeps_original_cover_and_owned_lock[foreign_context]', 'tests/unit/execution/test_native_trade_close.py::test_foreign_task_cannot_borrow_original_model_parent_or_release_its_lock', 'tests/unit/execution/test_native_trade_close.py::test_copied_wrapper_and_partial_model_successor_do_not_retire_original_lock', 'tests/unit/execution/test_native_trade_close.py::test_same_original_reducing_fills_are_staged_before_original_flat_reconcile')
assert sys.platform=='win32' and sys.version_info[:3]==(3,14,6)
assert tuple(json.loads((Q/'MODEL_SELECTORS.json').read_text(encoding='utf-8')))==SELECTORS
def capture():
 index=subprocess.check_output(['git','-C',str(WT),'ls-files','-s']);paths=subprocess.check_output(['git','-C',str(WT),'ls-files'],text=True).splitlines();physical={p:hashlib.sha256((WT/p).read_bytes()).hexdigest() for p in paths if p.startswith(('src/','tests/','deps/')) or p=='pyproject.toml'}
 return {'head':subprocess.check_output(['git','-C',str(WT),'rev-parse','HEAD'],text=True).strip(),'status':subprocess.check_output(['git','-C',str(WT),'status','--porcelain'],text=True),'index_text_sha256':hashlib.sha256(index).hexdigest(),'physical':physical}
before=capture();assert before['head']=='a516a71fd93455f9f44c62ecec3d959ba0bb21f4' and before['status']==''
sys.path.insert(0,str(WT));sys.path.insert(0,str(WT/'src'))
for name,expected in [('trader',WT/'src'/'trader'),('trader_domain',WT/'src'/'trader_domain'),('tests',WT/'tests')]:
 spec=importlib.util.find_spec(name);assert spec is not None and list(spec.submodule_search_locations)==[str(expected)]
import pytest
reports=[]
class Reports:
 def pytest_runtest_logreport(self,report):reports.append({'nodeid':report.nodeid,'when':report.when,'outcome':report.outcome})
try:
 result=int(pytest.main(['-q','-x',*SELECTORS],plugins=[Reports()]))
finally:
 after=capture();same=before==after
 packet={'kind':'HOST_WINDOWS_MODEL_DIAGNOSTIC_NOT_NATIVE_ACCEPTANCE','python':sys.version,'platform':sys.platform,'selectors':SELECTORS,'before':before,'after':after,'identity_held':same,'reports':reports,'native':'All10 remain nativeUNRUN; no Docker/SQL/Source physical receipt claim'}
 (Q/'HOST_MODEL_RESULT.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
 if not same:raise RuntimeError('HOST_MODEL_SOURCE_IDENTITY_CHANGED')
raise SystemExit(result)
