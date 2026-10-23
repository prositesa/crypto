import importlib,json,hashlib
from pathlib import Path
modules={'trader_domain.settlement': 'src/trader_domain/settlement.py', 'trader_domain.risk_money': 'src/trader_domain/risk_money.py', 'trader_domain.risk_inputs': 'src/trader_domain/risk_inputs.py', 'trader_domain.venue_liquidation': 'src/trader_domain/venue_liquidation.py', 'trader.config.consistency': 'src/trader/config/consistency.py', 'tests.architecture.test_risk_static': 'tests/architecture/test_risk_static.py'}
root=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\kr1-independent\\campaign-336f8432f63b\\execution-copy')
result={}
for name,relative in modules.items():
 module=importlib.import_module(name)
 path=Path(module.__file__).resolve()
 assert path==(root/relative).resolve(),(name,str(path))
 result[name]={'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
print(json.dumps(result))
