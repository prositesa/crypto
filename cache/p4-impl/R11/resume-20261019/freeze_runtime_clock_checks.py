"""Freeze root-reviewed new clock-bundle source/test and unchanged canonical baseline."""
import argparse,ast,hashlib,json
from datetime import UTC,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4];HERE=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(name,value):
    with (HERE/name).open('x',encoding='utf-8',newline='\n') as stream:json.dump(value,stream,indent=2);stream.write('\n')
parser=argparse.ArgumentParser()
parser.add_argument('--domain',required=True);parser.add_argument('--admin',required=True);parser.add_argument('--test',required=True)
args=parser.parse_args()
new={'src/trader_domain/clock_service.py':args.domain,'src/trader/admin/ctl/clock_service.py':args.admin,'tests/unit/ctl/test_clock_service.py':args.test}
before=json.loads((HERE/'runtime-clock-bootstrap-root-baseline/tracked-before.json').read_bytes())
assert len(before)==921 and set(new).isdisjoint(before)
current={}
for name in sorted(set(before)|set(new)):
    p=ROOT/name;assert p.is_file() and not p.is_symlink() and not p.is_junction(),name
    current[name]=sha(p)
assert len(current)==924
assert all(current[name]==digest for name,digest in before.items()),'An old canonical input changed'
assert all(current[name]==digest for name,digest in new.items())
for name in new:ast.parse((ROOT/name).read_bytes())
production={'trader_domain.clock_service': 'src/trader_domain/clock_service.py', 'trader.admin.ctl.clock_service': 'src/trader/admin/ctl/clock_service.py', 'trader.risk.memory_store': 'src/trader/risk/memory_store.py', 'trader.risk.clock_source': 'src/trader/risk/clock_source.py', 'trader_domain.clock': 'src/trader_domain/clock.py', 'trader.adapters.binance.adapter': 'src/trader/adapters/binance/adapter.py', 'trader.adapters.binance.client': 'src/trader/adapters/binance/client.py', 'trader.adapters.binance.market_client': 'src/trader/adapters/binance/market_client.py', 'trader.adapters.binance.endpoints': 'src/trader/adapters/binance/endpoints.py', 'trader.adapters.base.transport.signing': 'src/trader/adapters/base/transport/signing.py', 'trader.marketdata.clock_sync': 'src/trader/marketdata/clock_sync.py', 'trader.marketdata.restmeter': 'src/trader/marketdata/restmeter.py', 'trader.marketdata.session': 'src/trader/marketdata/session.py', 'trader_domain.market_ports': 'src/trader_domain/market_ports.py', 'trader.adapters.binance.settings': 'src/trader/adapters/binance/settings.py'}
modules=('tests/unit/ctl/test_clock_service.py','tests/architecture/test_tripwires.py','tests/architecture/test_import_contracts.py')
expected={name:current[name] for name in (*production.values(),*modules)}
assert len(expected)==18
write('runtime-clock-canonical-freeze.json',current);write('runtime-clock-linux-pins.json',expected)
review={'utc':datetime.now(UTC).isoformat(),'scope':'Root full two new sources/new tests review; no runtime yet','expected':expected,'canonical':924,'all921_old_inputs_unchanged':True,'new_paths':sorted(new),'canonical_freeze_before_first_windows':sha(HERE/'runtime-clock-canonical-freeze.json'),'phase_acceptance':False,'limits':'Additive native producer only; old runtime hooks unchanged/no ENTRY/full R11'}
write('runtime-clock-root-test-review.json',review)
print(json.dumps({'root_review_sha256':sha(HERE/'runtime-clock-root-test-review.json'),'pins':18,'canonical':924}))
