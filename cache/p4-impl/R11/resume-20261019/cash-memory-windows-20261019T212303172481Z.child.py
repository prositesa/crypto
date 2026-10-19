import sys, pathlib, importlib, hashlib, json, os
root=pathlib.Path('C:\\Users\\NSDAA\\CRYPTO')
sys.path.insert(0,str(root))
origins={}
for name,rel in {'trader.risk.memory_store': 'src/trader/risk/memory_store.py', 'tests.unit.risk.test_memory_store': 'tests/unit/risk/test_memory_store.py', 'tests.unit.risk.test_cash_memory': 'tests/unit/risk/test_cash_memory.py', 'trader.risk.cash': 'src/trader/risk/cash.py', 'trader.risk.reservations': 'src/trader/risk/reservations.py', 'trader_domain.risk_book': 'src/trader_domain/risk_book.py', 'trader_domain.risk_verify': 'src/trader_domain/risk_verify.py', 'trader_domain.risk_inputs': 'src/trader_domain/risk_inputs.py', 'trader_domain.risk_replay': 'src/trader_domain/risk_replay.py'}.items():
 m=importlib.import_module(name); p=pathlib.Path(m.__file__).resolve(); assert p==root/rel,(name,p); origins[name]={"path":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
import pytest
exit_code=pytest.main(['tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', '-q', '--basetemp', 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-tmp-20261019T212303172481Z', '--junitxml', 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-windows-20261019T212303172481Z.xml'])
from hypothesis import settings
info={"sys_version":sys.version,"executable":sys.executable,"implementation":sys.implementation.name,"platform":sys.platform,"pycache_prefix":sys.pycache_prefix,"origins":origins,"HYPOTHESIS_PROFILE":os.environ.get("HYPOTHESIS_PROFILE"),"max_examples":settings.default.max_examples,"pytest_exit":int(exit_code)}
pathlib.Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p4-impl\\R11\\resume-20261019\\cash-memory-windows-20261019T212303172481Z.identity.json').write_text(json.dumps(info,indent=2),encoding="utf-8")
assert settings.default.max_examples==500
raise SystemExit(exit_code)
