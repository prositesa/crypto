from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
PIN = '4e73a0d8e1f48d8c57d0f5fdc5645bc9afba0082'
Q = R / '.cache/external-components-20261107/current-phase56/ccxt' / PIN
UP = Q / 'upstream'
manifest = json.loads((Q / 'SOURCE_MANIFEST.json').read_text(encoding='utf-8'))
for item in manifest['files']:
    assert hashlib.sha256((UP/item['path']).read_bytes()).hexdigest() == item['sha256']

def funcs(text):
    result = {}
    def walk(nodes, prefix=''):
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                key = prefix+n.name
                result[key] = {'line':n.lineno, 'end':n.end_lineno, 'ast_sha256':hashlib.sha256(ast.dump(n, include_attributes=False).encode()).hexdigest()}
            elif isinstance(n, ast.ClassDef):
                walk(n.body, prefix+n.name+'.')
    walk(ast.parse(text).body)
    return result

rows = {}
for venue in ['binance','bybit','okx','krakenfutures']:
    p = UP / f'python/ccxt/{venue}.py'
    text = p.read_text(encoding='utf-8')
    tree = ast.parse(text)
    cls = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==venue)
    describe = next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='describe')
    mappings = {}
    for n in ast.walk(describe):
        if not isinstance(n,ast.Dict): continue
        for k,v in zip(n.keys,n.values):
            if isinstance(k,ast.Constant) and k.value in ('has','features') and isinstance(v,ast.Dict):
                entries={}
                for a,b in zip(v.keys,v.values):
                    if isinstance(a,ast.Constant) and isinstance(a.value,str):
                        try: value=ast.literal_eval(b)
                        except (ValueError,TypeError): value={'expression':ast.unparse(b)}
                        entries[a.value]={'value':value,'line':b.lineno}
                mappings[k.value]=entries
    rows[venue]={'path':str(p.relative_to(Q)).replace('\\','/'),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'methods':funcs(text),'declarations_not_product_proof':mappings}

native_paths = ['src/trader_domain/venues.py','src/trader_domain/contract_family.py',
'src/trader_domain/binance_write.py','src/trader_domain/bybit_write.py','src/trader_domain/okx_write.py','src/trader_domain/linear_write.py',
'src/trader_domain/venue_models.py','src/trader_domain/venue_profile.py','src/trader_domain/outcomes.py',
'src/trader/adapters/binance/parse_instrument_risk.py','src/trader/adapters/binance/parse_trade.py','src/trader/adapters/binance/trade_endpoints.py','src/trader/adapters/binance/trade_face.py','src/trader/adapters/binance/recon_reads.py',
'src/trader/adapters/bybit/parse_instruments.py','src/trader/adapters/bybit/outcomes.py','src/trader/adapters/bybit/trade_face.py','src/trader/adapters/bybit/trade_endpoints.py','src/trader/adapters/bybit/recon_reads.py',
'src/trader/adapters/okx/parse_instruments.py','src/trader/adapters/okx/outcomes.py','src/trader/adapters/okx/trade_face.py','src/trader/adapters/okx/trade_endpoints.py','src/trader/adapters/okx/recon_reads.py',
'src/trader/adapters/kraken/outcomes.py','src/trader/adapters/kraken/budget.py',
'src/trader/adapters/base/gate_face.py','src/trader/adapters/base/write_lanes.py','src/trader_domain/exec_machine.py']
native = {}
head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip()
for name in native_paths:
    data=subprocess.run(['git','show',f'{head}:{name}'],cwd=R,capture_output=True,check=False)
    if data.returncode:
        native[name]={'status':'ABSENT_AT_THIS_HEAD','stderr':data.stderr.decode('utf-8').strip()}
        continue
    text=data.stdout.decode('utf-8')
    native[name]={'sha256':hashlib.sha256(data.stdout).hexdigest(),'nodes':funcs(text)}
metadata=tomllib.loads((UP/'pyproject.toml').read_text(encoding='utf-8'))
out={'kind':'STATIC_REFERENCE_INVENTORY_NO_IMPORT_EXECUTION_OR_ADOPTION',
'utc':datetime.datetime.now(datetime.UTC).isoformat(),'upstream_pin':PIN,'native_head':head,
'license':'Exact pinned LICENSE.txt MIT; source reference only, no copied product code',
'upstream':rows,'native':native,
'upstream_declared_dependencies':metadata['project']['dependencies'],
'dependency_status':'Not installed or resolved. Exact metadata retained; some ranges remain. CPython3.14 classifiers are declarations, not ARM/runtime proof.',
'scope':{'P5_sha256':hashlib.sha256((R/'.cache/p5-design/PLAN.md').read_bytes()).hexdigest(),'amendment':'EXTERNAL-COMPONENTS-20261107/P5 owning delivery, existing AMENDMENT5 SafeBox custody remains'},
'acceptance':'Matrix/gaps/disposition pending; static source presence never proves native runtime/venue support/gates'}
prior = Q/'STATIC_SOURCE_INVENTORY.json'
if prior.exists():
    history = Q/'STATIC_SOURCE_INVENTORY_INITIAL_PATH_DISCOVERY.json'
    assert not history.exists()
    history.write_bytes(prior.read_bytes())
out['initial_path_discovery'] = 'Initial inventory used trader/execution/exec_machine.py which is absent; rg --files found actual trader_domain/exec_machine.py. This was a requested-path lookup, not a measured missing product or implementation gap. Original inventory preserved.'
prior.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
short={}
for v,d in rows.items():
    short[v]={'declared':{k:x for k,x in d['declarations_not_product_proof'].get('has',{}).items() if k in ['createOrder','editOrder','cancelOrder','fetchOrder','fetchOpenOrders','fetchClosedOrders','fetchPositions','fetchPositionMode','setPositionMode','setMarginMode','reduceOnly','createReduceOnlyOrder','createPostOnlyOrder','createStopOrder','createTrailingPercentOrder']},'selected_methods':{k:x['line'] for k,x in d['methods'].items() if k.split('.')[-1] in ['parse_market','parse_markets','create_order_request','handle_errors','set_position_mode','set_margin_mode']}}
print(json.dumps({'upstream':short,'native_absent':[p for p,d in native.items() if d.get('status')],'native_head':head},ensure_ascii=False,indent=2))
