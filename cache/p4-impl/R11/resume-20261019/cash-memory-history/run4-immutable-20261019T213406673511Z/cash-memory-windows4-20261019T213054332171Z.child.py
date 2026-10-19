import sys,pathlib,hashlib,json,os
root=pathlib.Path('C:\\Users\\NSDAA\\CRYPTO')
sys.path.insert(0,str(root))
import pytest
state={"reached_collection":False,"deselected_ids":[]}
def proof():
 from hypothesis import settings
 origins={}
 for name,rel in {'trader.risk.memory_store': 'src/trader/risk/memory_store.py', 'tests.unit.risk.test_memory_store': 'tests/unit/risk/test_memory_store.py', 'tests.unit.risk.test_cash_memory': 'tests/unit/risk/test_cash_memory.py', 'trader.risk.cash': 'src/trader/risk/cash.py', 'trader.risk.reservations': 'src/trader/risk/reservations.py', 'trader_domain.risk_book': 'src/trader_domain/risk_book.py', 'trader_domain.risk_verify': 'src/trader_domain/risk_verify.py', 'trader_domain.risk_inputs': 'src/trader_domain/risk_inputs.py', 'trader_domain.risk_replay': 'src/trader_domain/risk_replay.py'}.items():
  m=sys.modules.get(name)
  if m is None: origins[name]={"missing":True};continue
  p=pathlib.Path(m.__file__).resolve(); cached=pathlib.Path(m.__cached__)
  origins[name]={"path":str(p),"expected_path":str(root/rel),"path_matches":p==root/rel,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"cached":str(cached),"private_cached":cached.is_relative_to(pathlib.Path(sys.pycache_prefix)),"cache_exists":cached.exists()}
 return {"sys_version":sys.version,"executable":sys.executable,"implementation":sys.implementation.name,"platform":sys.platform,"pycache_prefix":sys.pycache_prefix,"dont_write_bytecode":sys.dont_write_bytecode,"origins":origins,"HYPOTHESIS_PROFILE":os.environ.get("HYPOTHESIS_PROFILE"),"max_examples":settings.default.max_examples,**state}
class Proof:
 def pytest_deselected(self,items): state["deselected_ids"].extend(item.nodeid for item in items)
 def pytest_collection_finish(self,session):
  state["reached_collection"]=True;state["collected_ids"]=[item.nodeid for item in session.items]
  assert state["deselected_ids"]==['tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection']
  assert 'tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection' not in state["collected_ids"]
  info=proof();assert info["max_examples"]==500;assert sys.dont_write_bytecode
  assert all(v.get("path_matches") and v.get("private_cached") for v in info["origins"].values())
  with pathlib.Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-windows3-20261019T212905434638Z.collection.json').open("xb") as f:f.write(json.dumps(info,indent=2).encode())
exit_code=None
try:
 exit_code=int(pytest.main(['tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', '-q', '--deselect', 'tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection', '--basetemp', 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-tmp-20261019T212905434638Z', '--junitxml', 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-windows3-20261019T212905434638Z.xml'],plugins=[Proof()]))
finally:
 info=proof();info["pytest_exit"]=exit_code
 with pathlib.Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-windows3-20261019T212905434638Z.identity.json').open("xb") as f:f.write(json.dumps(info,indent=2).encode())
raise SystemExit(exit_code)
