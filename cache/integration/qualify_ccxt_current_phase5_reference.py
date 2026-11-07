from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
PIN='4e73a0d8e1f48d8c57d0f5fdc5645bc9afba0082'
Q=R/'.cache/external-components-20261107/current-phase56/ccxt'/PIN
UP=Q/'upstream'
inventory=json.loads((Q/'STATIC_SOURCE_INVENTORY.json').read_text(encoding='utf-8'))
HEAD=inventory['native_head']

def source(path):
    return subprocess.check_output(['git','show',f'{HEAD}:{path}'],cwd=R).decode('utf-8')

def sha(data): return hashlib.sha256(data).hexdigest()

def anchor(path,node=None,up=False):
    text=(UP/path).read_text(encoding='utf-8') if up else source(path)
    tree=ast.parse(text)
    result={'path':path,'source':PIN if up else HEAD,'sha256':sha(text.encode('utf-8'))}
    if node:
        found=[n for n in ast.walk(tree) if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==node]
        assert len(found)==1,(path,node,len(found))
        n=found[0];result.update(node=node,line=n.lineno,end=n.end_lineno,ast_sha256=sha(ast.dump(n,include_attributes=False).encode()))
    return result

# Compare exact source expressions, without importing/executing either project.
ntext=source('src/trader/adapters/okx/parse_instruments.py')
ntree=ast.parse(ntext)
nf=next(n for n in ntree.body if isinstance(n,ast.FunctionDef) and n.name=='parse_instrument')
mult=[n for n in ast.walk(nf) if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Mult)]
assert len(mult)==1 and all(x in ast.unparse(mult[0]) for x in ['ctVal','ctMult'])
utext=(UP/'python/ccxt/okx.py').read_text(encoding='utf-8')
uf=next(n for n in ast.walk(ast.parse(utext)) if isinstance(n,ast.FunctionDef) and n.name=='parse_market')
ucontracts=[]
for n in ast.walk(uf):
    if isinstance(n,ast.Dict):
        ucontracts += [v for k,v in zip(n.keys,n.values) if isinstance(k,ast.Constant) and k.value=='contractSize']
assert len(ucontracts)==1 and 'ctVal' in ast.unparse(ucontracts[0]) and 'ctMult' not in ast.unparse(ucontracts[0])
base=ast.parse((UP/'python/ccxt/base/exchange.py').read_text(encoding='utf-8'))
number=[n for n in ast.walk(base) if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='number']
assert len(number)==1 and isinstance(number[0].value,ast.Name) and number[0].value.id=='float'
fetch=next(n for n in ast.walk(base) if isinstance(n,ast.FunctionDef) and n.name=='fetch2')
assert any(isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='retries' for x in n.targets) and isinstance(n.value,ast.Constant) and n.value.value==0 for n in ast.walk(fetch))
assert 'maxRetriesOnFailure' in ast.unparse(fetch) and 'OperationFailed' in ast.unparse(fetch)
for venue in ['bybit','okx']:
    assert inventory['upstream'][venue]['declarations_not_product_proof']['has']['createPostOnlyOrder']['value'] is True
    assert 'TRADE_POST_ONLY_UNPROVEN' in source(f'src/trader_domain/{venue}_write.py')

measurements={
 'kind':'EXACT_SOURCE_EXPRESSION_COMPARISON_NOT_RUNTIME_OR_ACCEPTANCE',
 'okx_contract_value':{'native':anchor('src/trader/adapters/okx/parse_instruments.py','parse_instrument'),'native_expression':ast.unparse(mult[0]),'upstream':anchor('python/ccxt/okx.py','parse_market',True),'upstream_contractSize_expression':ast.unparse(ucontracts[0]),'meaning':'Native requires ctVal*ctMult, unified contractSize here uses ctVal; raw info still retains original row. Do not substitute unified number for native contract_value. Not a claim of live exchange discrepancy or CCXT defect.'},
 'number_type':{'upstream':anchor('python/ccxt/base/exchange.py',up=True),'line':number[0].lineno,'default':'float','meaning':'CCXT number can be configured; default unified numeric output is not our exact Decimal authority.'},
 'retry':{'upstream':anchor('python/ccxt/base/exchange.py','fetch2',True),'default_retries':0,'optional_retry':'maxRetriesOnFailure controls OperationFailed retries','meaning':'Do not claim CCXT retries all writes by default. Enabling generic retry cannot replace our durable UNKNOWN and reconciliation/no-duplicate rules.'},
 'post_only':{'upstream_declaration':True,'native_live_builder_refusal':'TRADE_POST_ONLY_UNPROVEN in Bybit and OKX','meaning':'Source declarations do not override our pending venue drill/capability policy.'}
}
(Q/'MEASURED_STATIC_DIFFERENCES.json').write_text(json.dumps(measurements,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

areas=['instrument_identity','quantity_contract_size','decimal_tick_lot_minimum_notional','account_position_margin_modes','new_order','reduce_only_post_only','conditional_trailing_protection','cancel_amend','order_client_ids','typed_errors','rate_budgets','reconciliation_unknown_no_duplicate']
common={
 'instrument_identity':'Native account VenueId plus InstrumentKey(segment, native symbol); never use CCXT unified symbol alone as a key.',
 'quantity_contract_size':'Retain native QuantityUnit and exact native size/value; unified contracts/amount never silently interpreted as base coin.',
 'decimal_tick_lot_minimum_notional':'Native Decimal/risk spec retains mandatory venue filters; retain missing/unverified fields rather than inventing zero/default.',
 'account_position_margin_modes':'Mode setup belongs to native MV22/KR19/FV owners; generic CCXT setter is not authenticated setup/flat-account evidence.',
 'new_order':'One native TX1 request/hash/DispatchKey, original gate allowlist, custody and guard. CCXT private signing/transport NOT_SELECTED.',
 'reduce_only_post_only':'Native effect/envelope and proven capability/drill rules remain authoritative; a true CCXT has flag does not admit LIVE action.',
 'conditional_trailing_protection':'Retain venue-specific trigger, child/parent, complete cover and UNKNOWN semantics; no generic attached-stop replacement.',
 'cancel_amend':'Only original target-bound native operation under original protection rules; wider external edit API does not widen scope.',
 'order_client_ids':'Existing native own-ID grammar, durable request identity and complete receipt provenance; no generated fallback substitutes for missing TX1 identity.',
 'typed_errors':'Compare external exact error map as reference; original venue-native evidence and unknown classification remain authoritative.',
 'rate_budgets':'One existing native account/venue budget and lane owner. CCXT per-instance throttle is not permission, a second budget, or guard authority.',
 'reconciliation_unknown_no_duplicate':'Timeout after possible send remains held UNKNOWN/INDETERMINATE until real native reads/proof. Never create a replacement order from an exception or an incomplete page.'
}
facts={
 'USD_M':{
  'upstream':'binance','native_venue':'binance','parser':'src/trader/adapters/binance/parse_instrument_risk.py',
  'instrument_identity':'USD_M native symbol and raw contractType/underlying determine family; non-ASCII symbols retained by existing native rules.',
  'quantity_contract_size':'BASE quantity; no inverse contract_size.',
  'decimal_tick_lot_minimum_notional':'PRICE_FILTER/LOT_SIZE/MARKET_LOT_SIZE/MIN_NOTIONAL plus percent bands and triggerProtect retained separately.',
  'account_position_margin_modes':'Native signed configuration reads and margin-type/leverage rows; required startup mode producer/guard remains separate.',
  'new_order':'BinanceTradeFace keyless gate writer rebuilds same original stored frame/hash before RPC.',
  'reduce_only_post_only':'Native builder pins effect/envelope and futures-specific params; no unqualified CCXT feature grant.',
  'conditional_trailing_protection':'Separate Algo Service with native order/algo IDs and fixed+trailing protection ownership.',
  'cancel_amend':'Explicit ORDER_CANCEL/ORDER_AMEND/ALGO_CANCEL rows, never generic cancel-all.',
  'order_client_ids':'Actual context request_id/client_id/hash required; upstream Binance can generate broker-prefix UUID when absent, not permitted as native recovery identity.',
  'typed_errors':'Original classify_write_outcome/gate reply retains NOT_SENT versus after-RPC INDETERMINATE.',
  'rate_budgets':'Original RateSource acquisition/release/settle with gate rate headers; no new CCXT instance budget.',
  'reconciliation_unknown_no_duplicate':'Original bounded BinanceReconReads; full page becomes partial/indeterminate, failed read never missing/flat. Current Source producer acceptance remains OPEN.'},
 'COIN_M':{
  'upstream':'binance','native_venue':'binance','parser':'src/trader/adapters/binance/parse_instrument_risk.py',
  'instrument_identity':'COIN_M segment is distinct from USD_M even when base/pair coincide; inverse family from exchange record.',
  'quantity_contract_size':'CONTRACT_INVERSE: integer contracts × native contractSize USD, inverse coin value handled by original arithmetic.',
  'decimal_tick_lot_minimum_notional':'Separate lot and market-lot filters; native min_notional None for COIN_M, not fabricated USD-M minimum.',
  'account_position_margin_modes':'COIN_M-specific native configuration availability; USD-M-only rows not treated as supported.',
  'new_order':'Explicit dapi original rows/frame; keyless gate and exact same custody rules.',
  'reduce_only_post_only':'Original Binance-specific envelope/position and unit handling, no universal spot/linear mapping.',
  'conditional_trailing_protection':'Native dapi algo rows carry algo_params_verified=False; CCXT shared has=true does not qualify those params.',
  'cancel_amend':'Explicit dapi order rows; unverified dapi Algo params remain refused.',
  'order_client_ids':'Own COIN_M segment-bound durable dispatch/order/algo identity, not unified symbol or external fallback CID.',
  'typed_errors':'Same original classifier with explicit COIN_M segment; do not borrow another segment error meaning.',
  'rate_budgets':'Original native account/rate governor and dapi endpoint policy.',
  'reconciliation_unknown_no_duplicate':'Absent native read rows (algo-by-ID/allAlgoOrders etc) refuse locally; no external flag upgrades completeness or absence proof.'},
 'BYBIT_LINEAR':{
  'upstream':'bybit','native_venue':'bybit','parser':'src/trader/adapters/bybit/parse_instruments.py',
  'instrument_identity':'Only native linear/LinearPerpetual/USDT quote+settle admission table; prelisting/closed/unknown excluded explicitly.',
  'quantity_contract_size':'BASE quantity; native unit separate from inverse/option markets also handled by external adapter.',
  'decimal_tick_lot_minimum_notional':'Original required tickSize/qtyStep/minOrderQty/maxOrderQty/maxMktOrderQty/minNotionalValue with exact Decimal.',
  'account_position_margin_modes':'positionIdx=0 only; account-wide margin setup owned by MV22, not per-order setter.',
  'new_order':'Native Limit IOC priced entry, price-band check, risk-increasing market entry refused; CCXT supports broader order types.',
  'reduce_only_post_only':'reduceOnly/closeOnTrigger/SMP native mapping; GTX refused as TRADE_POST_ONLY_UNPROVEN until drill.',
  'conditional_trailing_protection':'Native fixed stop via triggered reduce; additional trailingStop via trading-stop without overwriting stopLoss/takeProfit; attached_stop=False.',
  'cancel_amend':'Original CID cancel; amend=False/margin-type not built. Broader CCXT editOrder does not imply missing required IOC amend implementation.',
  'order_client_ids':'Original orderLinkId native grammar and exact durable DispatchContext; no optional missing client ID.',
  'typed_errors':'classify_bybit_write treats HTTP5xx and unknown/contradictory retCode as indeterminate; native latch separate.',
  'rate_budgets':'Original shared gate lane/rate owner and returned headers, native licensing before any bytes.',
  'reconciliation_unknown_no_duplicate':'Original BybitReconReads working book/orders/algos/history and own-ID checks; accepted ACK is ASYNC_ACCEPT, not fill or complete cover.'},
 'OKX_SWAP':{
  'upstream':'okx','native_venue':'okx','parser':'src/trader/adapters/okx/parse_instruments.py',
  'instrument_identity':'Native instId e.g. BTC-USDT-SWAP plus OKX_SWAP; unified BTC/USDT:USDT only a reference display.',
  'quantity_contract_size':'CONTRACT_LINEAR quantity; native exact ctVal*ctMult. Pinned unified contractSize uses ctVal; do not substitute.',
  'decimal_tick_lot_minimum_notional':'Native tickSz/lotSz/minSz/maxLmtSz/maxMktSz exact, pending upcChg retained; min_notional None preserved.',
  'account_position_margin_modes':'tdMode=isolated per-order, setup MV22 still owns net/account mode qualification.',
  'new_order':'Native IOC priced entry with expTime original horizon; emergency MARKET-reduce mapped optimal_limit_ioc.',
  'reduce_only_post_only':'Native reduceOnly+STP; GTX refused before drill. CCXT true createPostOnlyOrder not native qualification.',
  'conditional_trailing_protection':'Separate conditional SL and TP, sz contracts and mark trigger; additional move_order_stop; closeFraction unverified and refused.',
  'cancel_amend':'Native clOrdId/algoClOrdId target; amend=False and margin-type not built for current IOC policy.',
  'order_client_ids':'Existing32-alphanumeric own ID grammar, constant native tag, original stored expiry/context; no external ID normalization.',
  'typed_errors':'classify_okx_write validates top code plus all subcodes; HTTP200 alone not success, unknown/5xx indeterminate.',
  'rate_budgets':'Original native shared lanes/licensing/bands; CCXT throttle not a replacement.',
  'reconciliation_unknown_no_duplicate':'Original native OKX signed reads and separate Algo store; ASYNC_ACCEPT never proves fill/complete protective coverage.'},
 'KRAKEN_PF':{
  'upstream':'krakenfutures','native_venue':'kraken','parser':'src/trader_domain/contract_family.py',
  'instrument_identity':'Native KRAKEN_PF admitted crypto PF_ segment, not PI_/FI_/FF_/options; KR/FV ownership unchanged.',
  'quantity_contract_size':'Native BASE table row; external generic contractSize from market response is reference only, not a wider admitted family.',
  'decimal_tick_lot_minimum_notional':'Current main has domain unit/arithmetic and KR budgets/outcomes; complete native KR4 instrument/current transport qualification must be traced through existing KR owner/WIP before readiness.',
  'account_position_margin_modes':'Existing KR19 plan requires maxLeverage/isolated and USD pnlPreferences under guard; external setMarginMode=false does not erase required native setup.',
  'new_order':'KR16/guard original native sendorder qualification OPEN; broad external createOrder=true not a completed native private path.',
  'reduce_only_post_only':'KR-W1 exact reduceOnly, triggerSignal=mark and own-ID rules remain native owner scope; no external enablement.',
  'conditional_trailing_protection':'KR fixed stop/take-profit/trailing needs original guard/backstop/complete-cover and child evidence qualification; not supplied by CCXT flags.',
  'cancel_amend':'KR-W2/W3 target-bound rules including last protective stop; generic editOrder supports more shapes than native policy.',
  'order_client_ids':'Native cliOrdId ownership and actual request provenance; CCXT order ID mapping not custody.',
  'typed_errors':'Current main native classify_kraken_read/alerts, no inference that read errors qualify private-write UNKNOWN.',
  'rate_budgets':'Existing native Kraken budget source; private grant/setup/guard qualification remains with KR owners.',
  'reconciliation_unknown_no_duplicate':'Native KR17/18 acceptance remains OPEN; current-main absence alone not global code absence, retained PR43 and later owners must be reconciled before any implementation claim.'}
}
matrix=[]
for segment,d in facts.items():
    for area in areas:
        matrix.append({'segment':segment,'area':area,'native_fact_at_head':d[area],
          'native_anchor':anchor(d['parser']),
          'upstream_reference':{'adapter':d['upstream'],'source_pin':PIN,'capability_declarations':'STATIC_SOURCE_INVENTORY.json/upstream/'+d['upstream']+'/declarations_not_product_proof','method_anchors':'STATIC_SOURCE_INVENTORY.json/upstream/'+d['upstream']+'/methods'},
          'required_preservation':common[area], 'disposition':'REFERENCE_ONLY','runtime_support':'NOT_PROVEN_BY_THIS_SOURCE_COMPARISON'})
assert len(matrix)==60 and len({(x['segment'],x['area']) for x in matrix})==60

guards=[
 ('tests/unit/adapters/okx/test_public_reads.py','test_contract_value_is_exact_product_with_host_decimal_precision_irrelevant'),
 ('tests/unit/adapters/binance/test_parse_instrument_risk.py','test_coin_m_contracts_have_step_one_their_contract_size_and_no_minimum_notional'),
 ('tests/unit/adapters/binance/test_trade_face.py','test_foreign_reply_is_unknown_and_never_retried'),
 ('tests/unit/adapters/binance/test_trade_face.py','test_lost_gate_answer_settles_as_unknown_and_local_refusal_releases')]
tests=[anchor(p,n) for p,n in guards]
debts=[
 {'id':'P5-CCXT-NATIVE-01','owner':'Root + Recon PR156 exact current source','state':'OPEN','requirement':'Real first-reception QUERY/STREAM boot, complete native reconciliation/cover effects and async SYSTEM startup recovery; source-only patches/third-party API do not qualify original producer.'},
 {'id':'P5-CCXT-NATIVE-02','owner':'Root + UID PR149/155 + existing E17 producers','state':'OPEN','requirement':'Actual PAPER ACTIVE configuration/fees, original economic genesis/S9 state, consumed native graph/guard/prepared/default factory and native/current gates; no extra CCXT order/risk authority.'},
 {'id':'P5-CCXT-MODES-03','owner':'Root existing MV22/KR19/FV phase owners','state':'OPEN','requirement':'Original authenticated setup/capability/drill qualification under current plans; references do not auto-enable post-only/close-fraction/COIN-M algo params or broaden flat-account rules.'},
 {'id':'P5-CCXT-KR-04','owner':'Root coordination + existing KR/FV owners; preserve PR43 WIP','state':'OPEN','requirement':'Trace actual delivered/retained KR4-19 source, integrate missing current-phase prerequisites through existing ownership. Current main only is not proof no implementation exists elsewhere.'},
 {'id':'P5-CCXT-ACCEPT-05','owner':'Root responsible existing phase gates/deployment owners','state':'OPEN','requirement':'Acceptance timeout-after-send/no duplicate, complete reconciliation and unchanged risk ceilings on actual native current source, affected/full x86+nativeARM gates, integrated review, verified merges and required deployment/release. This inventory is not a new gate pass.'}
]
result={
 'format':'phase5-ccxt-native-reference-comparison.v1','utc':datetime.datetime.now(datetime.UTC).isoformat(),
 'owner':'Root01a187fc personally; no extra Claude assignment',
 'upstream_pin':PIN,'upstream_version':'4.5.92','native_head':HEAD,
 'source_manifest_sha256':sha((Q/'SOURCE_MANIFEST.json').read_bytes()),
 'static_inventory_sha256':sha((Q/'STATIC_SOURCE_INVENTORY.json').read_bytes()),
 'scope':inventory['scope'],'disposition':'REFERENCE_ONLY',
 'subdispositions':{'pinned_public_static_capability_precision_error_comparison':'ADOPTED_AS_REFERENCE_ONLY_NO_CODE_COPIED','private_signer_transport_executor':'NOT_SELECTED_FOR_CURRENT_NATIVE_PRODUCT','optional_public_backfill_runtime':'NOT_SELECTED_NOW; later measured P12 BT5-6 owner may requalify'},
 'license_dependencies':{'license':'MIT exact pinned LICENSE.txt','code_incorporation':'NONE; no redistribution/code copy into product','dependencies':'Exact pyproject/package metadata retained. No dependencies installed or resolved; classifier/requires-python not ARM3.14 compatibility proof. Runtime/transitive/wheel qualification required only if a later adoption is proposed.'},
 'methods':'Read exact public pinned source and original committed product objects; stdlib AST inventory/expression checks only. No import/runtime/credentials/private endpoints/signing/package scripts/network capture/CLI calls.',
 'measured_static_differences':'MEASURED_STATIC_DIFFERENCES.json', 'matrix':matrix,
 'existing_native_controls_ast_qualified_not_replayed':tests,
 'unmerged_source_scope':'Existing PR149/155/156 and P6 TRAIN7 stay independently owned; no claim their new source has native/full acceptance. Existing KR retained WIP PR43 not discarded.',
 'readiness_debts':debts,'bounded_result':'Pinned license/source/reference matrix and disposition delivered; actual current5 acceptance OPEN on named original-native requirements.',
 'tests':'No product source changed. Existing relevant controls inventoried, no repeated GREEN gate or foreign runtime execution. Source-disposition review later integrated with actual acceptance.',
 'phase5':'OPEN','phase6':'OPEN'}
out=Q/'NATIVE_PRODUCT_OPERATION_MATRIX.json'
assert not out.exists()
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'matrix':str(out),'rows':len(matrix),'sha256':sha(out.read_bytes()),'disposition':result['disposition'],'actual_acceptance':'OPEN','new_product_source':False}))
