import sys,pathlib,hashlib,json,os
root=pathlib.Path('C:\\Users\\NSDAA\\CRYPTO')
sys.path.insert(0,str(root))
import pytest
state={"reached_collection":False}
class Proof:
 def pytest_collection_finish(self,session): state["reached_collection"]=True
exit_code=None
try:
 exit_code=int(pytest.main(['tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', '-q', '--basetemp', 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-tmp-20261019T212402569944Z', '--junitxml', 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-windows2-20261019T212402569944Z.xml'],plugins=[Proof()]))
finally:
 from hypothesis import settings
 origins={}
 for name,rel in {'trader.risk.memory_store': 'src/trader/risk/memory_store.py', 'tests.unit.risk.test_memory_store': 'tests/unit/risk/test_memory_store.py', 'tests.unit.risk.test_cash_memory': 'tests/unit/risk/test_cash_memory.py', 'trader.risk.cash': 'src/trader/risk/cash.py', 'trader.risk.reservations': 'src/trader/risk/reservations.py', 'trader_domain.risk_book': 'src/trader_domain/risk_book.py', 'trader_domain.risk_verify': 'src/trader_domain/risk_verify.py', 'trader_domain.risk_inputs': 'src/trader_domain/risk_inputs.py', 'trader_domain.risk_replay': 'src/trader_domain/risk_replay.py'}.items():
  m=sys.modules.get(name)
  if m is None: origins[name]={"missing":True};continue
  p=pathlib.Path(m.__file__).resolve(); cached=pathlib.Path(m.__cached__)
  origins[name]={"path":str(p),"expected_path":str(root/rel),"path_matches":p==root/rel,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"cached":str(cached),"private_cached":cached.is_relative_to(pathlib.Path(sys.pycache_prefix)),"cache_exists":cached.exists()}
 info={"sys_version":sys.version,"executable":sys.executable,"implementation":sys.implementation.name,"platform":sys.platform,"pycache_prefix":sys.pycache_prefix,"origins":origins,"HYPOTHESIS_PROFILE":os.environ.get("HYPOTHESIS_PROFILE"),"max_examples":settings.default.max_examples,"pytest_exit":exit_code,**state}
 pathlib.Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-windows2-20261019T212402569944Z.identity.json').write_text(json.dumps(info,indent=2),encoding="utf-8")
assert settings.default.max_examples==500
assert all(v.get("path_matches") and v.get("private_cached") and v.get("cache_exists") for v in origins.values())
raise SystemExit(exit_code)
