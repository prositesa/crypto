from pathlib import Path
import ast
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'genuine-genesis-positive-v1'/'risk-listing-failure-diagnostic-v1'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
assert git('rev-parse','HEAD').decode().strip()=='90e0971a77003573e198b62c915b1ba32602a72a'
assert not git('status','--porcelain')
paths=['src/trader/admin/ctl/market_real_wiring.py','src/trader/admin/ctl/market_source.py','src/trader/adapters/binance/market_client.py','src/trader/risk/market_source.py','src/trader/risk/inputs.py','src/trader/sys/service/paper_profiles.py']
raw=(W/'tests/unit/binance_market/rest_data/exchange_info_fapi.json').read_bytes()
row=next(r for r in json.loads(raw)['symbols'] if r['symbol']=='BTCUSDT')
report={
 'status':'READONLY_ORIGINAL_BINDING_PREFLIGHT_NOT_ACTUAL_CAUSE_OR_NATIVE_ACCEPTANCE',
 'head':git('rev-parse','HEAD').decode().strip(),
 'sources':{p:sha((W/p).read_bytes()) for p in paths},
 'construction':[
  'BinanceMarketWiring.runtime constructs SAME bundle/clock/budgets, exact Source and original Hub; source.bind(hub) executes BEFORE yielding actual MarketRuntime. No Hub.start has yet run.',
  'Source.bind validates original Hub/service/meteredRest/SystemClock/sourceWriter; _registry includes actual BinanceMarketClient operations, same owner and once-bound sink. It authenticates risk read graph, captures original controller root, binds same operation census and sets _ready=True before runtime yield.',
  'Source._source_begin therefore admits a genuine RISK_LISTING read before Hub.start using original active invocation, actual unsigned ReadClient/settings/transport/budgets/Clock methods; no alias actor, fake authority or manually bound source.',
  'Original fetch_instrument_risk still performs real HTTP and original parser, stores original terminal with original now_utc_ns, invokes original complete/end; caller timing grants no status or retry exemption.',
 ],
 'conditional_ordering':'If actual diagnostic proves valid returned BTC but refused current publication, moving ONLY original genuine fetch before Hub.start can establish original complete read without competing Hub producers. No code change authorized from this preflight alone; actual diagnostic remains necessary.',
 'freshness':[
  'Retain original InstrumentRiskListing.as_of_utc_ns, all original spec timestamps and HOST_UTC_UNMAPPED read_time_basis. No replacement with startup/current UTC.',
  'OwnedInstruments.instrument still checks CURRENT private same-family closure lineage on every projection, then authentic original owned row. Before-Hub read does not skip future closure or become ENTRY permission.',
  'Paper profile still invokes actual Core loan.check_current before and after capture; actual measured REST RTT freshness unchanged. Genuine funding cut/currentness remains independently enforced; no financial/risk/ACTIVE/GR1 permission minted by profile DATA.',
  'This read-only packet does NOT prove general listing-age freshness or production default composition. It preserves original source/filter semantics and bounded test setup only.',
 ],
 'raw_fixture':{'path':'tests/unit/binance_market/rest_data/exchange_info_fapi.json','sha256':sha(raw),'BTC':{k:row[k] for k in ['marginAsset','quoteAsset','status']}},
 'open':'Actual returned parsed listing/current owned/fence cause until diagnostic; first genuine GR1; foreign Runtime retirement control; final NativePaperClock/default factory/fullphase.',
 'no_execution':'AST/source/JSON reads only; no target imports, callbacks, native or tracked edits',
 'artifact_preparation':'Long new artifact basename write raised FileNotFound before write. Actual Q exists; shorter new basename used without altering any existing file.',
}
assert Q.is_dir()
(Q/'BEFORE_HUB.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({'path':str(Q/'BEFORE_HUB.json'),'sha256':sha((Q/'BEFORE_HUB.json').read_bytes())},indent=2))
