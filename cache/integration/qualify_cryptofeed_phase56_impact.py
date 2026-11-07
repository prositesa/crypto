from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import tomllib

R=Path('C:/Users/NSDAA/CRYPTO');PIN='f3e9096d4606656474f9dce6cf730e6ba7bf680e'
Q=R/'.cache/external-components-20261107/current-phase56/cryptofeed'/PIN;UP=Q/'upstream'
sha=lambda b:hashlib.sha256(b).hexdigest()
manifest=json.loads((Q/'SOURCE_MANIFEST.json').read_text(encoding='utf-8'))
for f in manifest['files']:assert sha((UP/f['path']).read_bytes())==f['sha256']
metadata=tomllib.loads((UP/'pyproject.toml').read_text(encoding='utf-8'))
assert metadata['project']['license']=='AGPL-3.0-or-later'
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip()

def inventory(path,up=False):
    data=(UP/path).read_bytes() if up else subprocess.check_output(['git','show',f'{head}:{path}'],cwd=R)
    tree=ast.parse(data.decode('utf-8'));nodes={};classes={}
    for n in tree.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
            nodes[n.name]={'line':n.lineno,'end':n.end_lineno,'ast_sha256':sha(ast.dump(n,include_attributes=False).encode())}
        if isinstance(n,ast.ClassDef):
            props={}
            for item in n.body:
                if isinstance(item,ast.Assign):
                    for target in item.targets:
                        if isinstance(target,ast.Name) and target.id in ('websocket_channels','provides_sequence_number','validates_sequence_number'):
                            props[target.id]={'expression':ast.unparse(item.value),'line':item.lineno}
                elif isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    nodes[n.name+'.'+item.name]={'line':item.lineno,'end':item.end_lineno,'ast_sha256':sha(ast.dump(item,include_attributes=False).encode())}
            classes[n.name]={'bases':[ast.unparse(x) for x in n.bases],'direct_declarations_only_not_runtime_support':props}
    return {'path':path,'source':PIN if up else head,'sha256':sha(data),'nodes':nodes,'classes':classes}

up_paths=['cryptofeed/exchanges/binance.py','cryptofeed/exchanges/binance_futures.py','cryptofeed/exchanges/binance_delivery.py','cryptofeed/exchanges/bybit.py','cryptofeed/exchanges/okx.py','cryptofeed/exchanges/kraken_futures.py','cryptofeed/feed.py','cryptofeed/connection_handler.py']
own_paths=['src/trader_domain/ws_book.py','src/trader_domain/order_book.py','src/trader_domain/market_quality.py','src/trader/adapters/binance/parse_stream.py','src/trader/adapters/bybit/stream_codec.py','src/trader/marketdata/book_sync.py','src/trader/marketdata/resync.py','src/trader/marketdata/ingest.py','src/trader/marketdata/publisher.py','src/trader/marketdata/feeds.py','src/trader/adapters/base/user_stream.py','src/trader/adapters/base/sbox_verbs.py','tests/unit/domain/test_ws_book.py']
upstream={p:inventory(p,True) for p in up_paths}
native={p:inventory(p) for p in own_paths}
fixtures=['tests/unit/binance_market/data/stream_frames.json','tests/unit/binance_market/data/stream_runs.json','tests/unit/binance_market/data/README.md','tests/unit/adapters/bybit/data/ws_orderbook50_btcusdt.json','tests/unit/adapters/bybit/data/README.md','tests/unit/domain/data/ws_book/okx_books_btc.json','tests/unit/domain/data/ws_book/okx_books5_btc.json','tests/unit/domain/data/ws_book/README.md','tests/unit/domain/data/ws_book/kraken/sol_sample.json','tests/unit/adapters/kraken/data/ws_errors_and_book_sol.json','tests/unit/adapters/kraken/data/README.md']
captured=[]
for p in fixtures:
    data=subprocess.check_output(['git','show',f'{head}:{p}'],cwd=R)
    if p.endswith('.json'):json.loads(data.decode('utf-8'))
    captured.append({'path':p,'source_head':head,'sha256':sha(data),'bytes':len(data),'grade':'Retained project fixture; original README capture/trim/limited-consumer label retained, not a new capture or runtime pass'})

cases=[
{'id':'CF-56-01','topic':'Product/channel identity','upstream':'binance futures/delivery and Bybit/OKX/Kraken generic instrument/channel classes; direct channel declarations saved','native':'Existing InstrumentKey/segment/native quantity and admitted product/HUMAN switch remain authoritative; generic library supports more families','impact':'REFERENCE_ONLY. No disabled product is enabled and no channel is claimed supported from a class name. FV spot/margin/inverse/dated/options coverage qualification stays existing owner requirement.'},
{'id':'CF-56-02','topic':'Binance USD-M and COIN-M depth continuity','upstream':'Pinned BinanceFutures original first update/pu continuity functions; BinanceDelivery source retained separately','native':'Original native Binance book snapshot/diff merge, queue bounds and freshness remain owner. Same captured U/u/pu runs retained','impact':'Reference cases only; do not infer generic spot sequence rule applies to USD-M/COIN-M. Same raw-capture differential runtime comparison not executed here, no accepted P1-3 gate replay.'},
{'id':'CF-56-03','topic':'Bybit snapshot/delta/reset/gap','upstream':'Bybit _book and provides_sequence_number direct declaration are primary source, not proof of same native conservative validation','native':'Original ws_book BybitBookSync requires increasing+1 or explicit snapshot/reset handling under retained MV-07 uncertainty; duplicates/out-of-order/gaps withdraw current book','impact':'Keep original conservative contract. External broader book update cannot silently weaken it; future adapter must use SAME captured streams and measured drift before any scope change.'},
{'id':'CF-56-04','topic':'OKX sequence, heartbeat and checksum','upstream':'Pinned _sequence_ok and _book use seqId/prevSeqId with snapshot/reset/empty update logic','native':'Original ws_book preserves exact seq predecessor, conservative reset/resync, empty heartbeat confirmation; checksum documented deprecated/fixed0 in existing captured source','impact':'REFERENCE_ONLY. No new checksum requirement guessed from generic feed support; any source/venue drift needs primary current evidence and owning amendment, not blind port.'},
{'id':'CF-56-05','topic':'Kraken book continuity and family','upstream':'KrakenFutures declares+validates sequence and supports broader PF/PI/FI/FF etc symbol families','native':'Existing KR5 ws_book per-product seq+1 and actual admitted PF crypto identity. Retained KR6 alert fixture explicitly grants no book replay/full-KR acceptance','impact':'Native KR4-9 actual consumer/target acceptance stays OPEN; do not promote retained alert or generic library declaration to book readiness. PR43 and other saved KR work preserved.'},
{'id':'CF-56-06','topic':'Trades, funding, open interest, liquidation','upstream':'Channel declarations and native normalized callback source retained; funding/OI can share ticker or poll paths rather than independent subscriptions','native':'Original native venue-specific units/cadence/nullable fields and FV ownership remain; a missing field never becomes zero/fresh','impact':'One owner per subscription. Two libraries on same venue/channel are not independent market sources. No new private subscription or risk/strategy truth owner.'},
{'id':'CF-56-07','topic':'Event versus receipt time and boot','upstream':'Callback timestamp parameters and normalized float vendor event timestamps are separate external DATA','native':'Original native nanosecond Clock/event facts required. Newly traced private relay Hub ingress vs later decoder receive/boot custody has own E11 native producer task','impact':'Public Cryptofeed callback cannot fix native private first-reception boot/Task/physical provenance. Never copy a current boot/late timestamp onto historical events; oldNone unknown preserved.'},
{'id':'CF-56-08','topic':'Decimal size/contract units','upstream':'Adapters use Decimal and Cython normalized types; generic product conversion exists','native':'Keep exact original Decimal, inverse contracts, OKX ctVal*ctMult/contracts, risk/market-facts units. No float normalized timestamp or contractSize accepted as price/quantity authority','impact':'REFERENCE_ONLY; type name or Decimal import is not native format/unit acceptance.'},
{'id':'CF-56-09','topic':'Disconnect, stale, resync and resource bounds','upstream':'Connection handler/feed lifecycle code retained as cases','native':'Existing supervisor/book/resync/rate/frame limits and freshness gates control entry; missing/stale/gap data withdraws availability','impact':'No second loop/feed owner/budget. Foreign reconnect success cannot publish stale native book or waive current Source/Store/Guard/runtime lifetimes.'},
{'id':'CF-56-10','topic':'Captured input differential and replay','upstream':'Exact pinned source retained, never imported or executed','native':'Original retained public capture manifests+digests listed; native accepted evidence remains reusable with unchanged inputs','impact':'Runtime cross-decoder/differential qualification is NOT_RUN. If selected as actual optional adapter/replay, owning MV/KR/FV/BT owner must qualify SAME raw inputs, provenance, gaps and all affected gates before adoption. Later BT bridge remains P12/P13, not silently pulled into5/6.'},
{'id':'CF-56-11','topic':'License and dependencies','upstream':'Exact AGPL-3.0-or-later root,16primaryfiles and pyproject3.0.4; Cython/order_book and ranged dependencies','native':'Current project LicenseRef-Proprietary; no code/dependency incorporated','impact':'REFERENCE_ONLY; runtime/whole code adoption NOT_SELECTED now. No claim separate process settles license. Any later source incorporation needs explicit selected-file/transitive compatible disposition and real Python3.14/nativeARM/bounds qualification.'},
{'id':'CF-56-12','topic':'Current phase5/6 prerequisite boundary','upstream':'Public data-feed comparison only; not key custody/signing/native order authority','native':'P5 real dispatch/recon/PAPER and P6 provider+SI9/Root/startup/deploy acceptance retain actual owners','impact':'New reference is explicitly included in current acceptance but cannot replace native executable producers. No LIVE/paid/key/credential/RouterOS/product-container changes.'}
]
channels=[]
for segment,adapter in [('USD_M','binance_futures'),('COIN_M','binance_delivery'),('BYBIT_LINEAR','bybit'),('OKX_SWAP','okx'),('KRAKEN_PF','kraken_futures')]:
    for channel in ['L2_BOOK','TRADES','FUNDING','OPEN_INTEREST']:
        channels.append({'segment':segment,'channel':channel,'upstream_exact_source':f'cryptofeed/exchanges/{adapter}.py','declaration_status':'See exact direct/inherited declaration AST inventory; NOT a runtime support proof','current_owner':'Existing MV5-8/MV12 and KR/FV equivalent, Root coordination readonly','disposition':'REFERENCE_ONLY','actual_native_support':'Existing owning source/capture/gate status governs, no new readiness from this inventory'})
result={'format':'cryptofeed-consumed-phase56-impact.v1','utc':datetime.datetime.now(datetime.UTC).isoformat(),'owner':'Root01a187fc personally readonly, native code owners unchanged','upstream_pin':PIN,'upstream_version':metadata['project']['version'],'native_source_head':head,'source_manifest_sha256':sha((Q/'SOURCE_MANIFEST.json').read_bytes()),'scope_plan_sha256':{p:sha((R/p).read_bytes()) for p in ['.cache/mv-design/PLAN.md','.cache/fv-design/PLAN.md','.cache/p5-design/PLAN.md','.cache/brain-design/PLAN.md']},'disposition':'REFERENCE_ONLY','runtime_adoption':'NOT_SELECTED_CURRENT_PRODUCT; no product source/dependency copied/installed/imported/run','upstream_source_inventory':upstream,'native_source_inventory':native,'same_input_inventory':captured,'channel_matrix':channels,'case_dispositions':cases,'dependencies_metadata_only':metadata['project']['dependencies'],'remaining_acceptance':'Existing native MV/KR/FV support/consumer/current gates stay OPEN per owner; any optional library adapter/differential/backfill/replay runtime adoption requires actual same-input/reference behavior/nativeARM/lock/license/freshness qualification. Source reference delivery is not that run. No accepted P1-3 recheck without changed/failed/measured concern.','full_phase5':'OPEN','full_phase6':'OPEN','checks':'PASS exact16primary hashes/license metadata, allselected source AST, retained fixture hashes+JSON syntax and20 unique segment×channel rows; no tests/native/foreign runtime executed'}
assert len(channels)==20 and len(cases)==12
out=Q/'PHASE56_CONSUMED_IMPACT.json';assert not out.exists();out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'channels':20,'cases':12,'disposition':'REFERENCE_ONLY','runtime_tests':'NOT_RUN','phase_acceptance':'OPEN'}))
