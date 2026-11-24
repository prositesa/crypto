from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61'
def git(*args): return subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if git('rev-parse','HEAD')!='3f8714b57da92bee093f9e628c3707cc20afa30e' or git('status','--porcelain'): raise RuntimeError('Preserve unexpected source state')
changes=[]
def edit(path, fn):
 p=repo/path;before=p.read_bytes();text=before.decode('utf-8');after=fn(text)
 if after==text: raise RuntimeError('Expected measured test hunk absent '+path)
 p.write_text(after,encoding='utf-8',newline='\n');changes.append({'path':path,'before_sha256':hashlib.sha256(before).hexdigest(),'after_sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
def parser(s):
 old='    ("ctl_", ControlReply),\n    ("unknown_", UnknownEvent),'
 if s.count(old)!=1: raise RuntimeError('Exact sample marker anchor')
 return s.replace(old,'    ("ctl_", ControlReply),\n    ("unknown_agg_trade_", AggregateTradeEvent),\n    ("unknown_", UnknownEvent),',1)
edit('tests/unit/binance_market/test_parse_stream.py',parser)
def rejection(s):
 anchor='\nDECODER = BinanceStreamDecoder()'
 s=s.replace(anchor,'\nfrom trader_domain.trade_display import AggregateTradeEvent, Ticker24hEvents\n'+anchor,1)
 s=s.replace('ALL_KINDS = (\n    BookTopEvent,','ALL_KINDS = (\n    AggregateTradeEvent,\n    Ticker24hEvents,\n    BookTopEvent,',1)
 return s
edit('tests/unit/binance_market/test_parse_stream_rejections.py',rejection)
def streams(s):
 s=s.replace('    assert public == {\n        "build_book_ticker",','    assert public == {\n        "build_all_tickers",\n        "build_aggregate_trade",\n        "build_book_ticker",',1)
 if s.count('        "!ticker@arr",')!=1: raise RuntimeError('Exact formerly invalid ticker parameter')
 s=s.replace('        "!ticker@arr",','        "!ticker@arr@1s",',1)
 old='{StreamKind.BOOK_TICKER, StreamKind.DEPTH, StreamKind.MARK_PRICE, StreamKind.KLINE}'
 if s.count(old)!=1: raise RuntimeError('Exact per-symbol external kind table')
 return s.replace(old,'{StreamKind.BOOK_TICKER, StreamKind.DEPTH, StreamKind.MARK_PRICE, StreamKind.KLINE, StreamKind.AGGREGATE_TRADE}',1)
edit('tests/unit/binance_market/test_stream_names.py',streams)
def ports(s):
 s=s.replace('    NullSink,\n    RateLimitSink,','    NullSink,\n    QuoteStatistics24hRest,\n    RateLimitSink,',1)
 s=s.replace('test_the_decoded_frame_type_is_the_closed_union_of_eight_variants','test_the_decoded_frame_type_is_the_closed_union_of_supported_variants',1)
 marker='    assert {member.__name__ for member in members} == {\n'
 s=s.replace(marker,marker+'        "AggregateTradeEvent",\n        "Ticker24hEvents",\n',1)
 s=s.replace('    StreamCatalog: {\n        "build_book_ticker",','    StreamCatalog: {\n        "build_all_tickers",\n        "build_aggregate_trade",\n        "build_book_ticker",',1)
 s=s.replace('    StreamDecoder: {"decode"},','    QuoteStatistics24hRest: {"fetch_usdm_quote_statistics_24h_observed"},\n    StreamDecoder: {"decode"},',1)
 s=s.replace('    assert len(protocols) == 8','    assert {protocol.name for protocol in protocols} == {port.__name__ for port in SURFACES}',1)
 s=s.replace('        "trader_domain.stream_seam",\n','        "trader_domain.stream_seam",\n        "trader_domain.trade_display",\n',1)
 return s
edit('tests/unit/domain/test_market_ports.py',ports)
(area/'direct-contract-repair.json').write_text(json.dumps({'measured_run':'DIAG-P6-TRADE-DIRECT-B','before_outcomes':{'failed':10,'passed':578},'before_archive_sha256':'7cb06074a2030fe3acc2776f7ffa1e3bb6cc2a72d681a514d29dacfda9438a9d','product_source_changed':False,'whole_functions_retired':[],'renamed_control':{'before':'test_the_decoded_frame_type_is_the_closed_union_of_eight_variants','after':'test_the_decoded_frame_type_is_the_closed_union_of_supported_variants','same_closed_union_control_preserved':True},'reclassified_parameter':{'before':'!ticker@arr expectedNone','after':'supported positive existing exact-kind table; negative replaced by !ticker@arr@1s','reason':'Only newly admitted exact stream form; unsupported interval remains refused'},'existing_base_protocol':'QuoteStatistics24hRest already present in6b source (static AST fact, no baseline runtime inferred)','changes':changes},indent=2)+'\n',encoding='utf-8',newline='\n')
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8')
line='- **P6-TRADE-DIRECT-CONTRACT-REPAIR-20261124:** official exact3f87 direct cohort RED10/578PASS (pytest3.07s,11runnerfindings includes failed step), full7-file archive7cb06074 byte-verified/owned freeze removed. Only four owned direct tests now recognize newly supported AggregateTrade/Ticker24h closed families/catalog read methods and exact pure DTO import. Keep every malformed/fuzz/no-write/no-I/O/no-float/no-default guard; replace obsolete invalid !ticker@arr with unsupported !ticker@arr@1s while valid exact form remains covered. Existing ninth QuoteStatistics24hRest protocol is already on6b; include its actual read-only method in surface controls. Whole functions retired0, closed-union control renamed without dropping cases; inventory direct-contract-repair.json. Product15 unchanged; static/Linuxevidence pending. Official current mergedUM+CM ticker scope verified before any host fixture; no extra DSTREAM subscription/source edit from earlier uncertainty.\n\n'
p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8',newline='\n')
p=repo/'docs/spec/mistakes-ledger.md';s=p.read_text(encoding='utf-8')
s+='''\n\n### 2026-11-24 Admitted external frame families left stale decoder test expectations\n\nThe first actual eight-file producer direct cohort returned578PASS/10FAIL, not11failed tests (the eleventh finding is the failed step), archive7cb06074. Historical captured aggTrade sample IDs still started unknown_, fuzz allowed-kind tuples had eight old families, catalog/Protocol surfaces omitted the two new read builders, and a duplicate !ticker@arr negative contradicted its new exact positive. Keep original captured bytes and all malformed/no-raise/no-write/no-I/O/no-float/no-default guards; update only the admitted typed families and exact L0 DTO dependency. Replace the newly valid negative name with an actually unsupported interval form, retain positive coverage, and include the already-existing ninth QuoteStatistics24hRest protocol's real read method instead of assuming eight from an old test count. No product repair or broad rule waiver follows from stale expected vocabularies. Before adding any venue feed, read current official migration semantics: !ticker@arr now merges UM+CM on both hosts; source's one fstream owner is intentional, and adding a guessed second host would not repair a measured failure. Actual Hub integration and full qualification remain unproven.\n'''
p.write_text(s,encoding='utf-8',newline='\n')
paths=[c['path'] for c in changes];python='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
subprocess.run([python,'-m','ruff','format','--no-cache',*paths],cwd=repo,check=True,encoding='utf-8')
commands=[['ruff','check','--no-cache',*paths],['ruff','format','--check','--no-cache',*paths],['mypy','--strict','--cache-dir',str(area/'direct-contract-mypy-v1'),*paths]]
for i,args in enumerate(commands):
 out=area/f'direct-contract-static-{i}.stdout.txt';err=area/f'direct-contract-static-{i}.stderr.txt'
 with out.open('wb') as o,err.open('wb') as e: subprocess.run([python,'-m',*args],cwd=repo,check=True,stdout=o,stderr=e)
 print(out.read_text(encoding='utf-8')[-800:],flush=True)
for row in changes: row['after_sha256']=hashlib.sha256((repo/row['path']).read_bytes()).hexdigest()
p=area/'direct-contract-repair.json';record=json.loads(p.read_text(encoding='utf-8'));record['changes']=changes;record['static']='Ruff/format4 + strictMypy4 GREEN';p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','test(p6): align closed read-only trade contracts with admitted frames','--push','HEAD:codex/p6-trade-join-01a20b61','docs/HANDOFF.md','docs/spec/mistakes-ledger.md',*paths],check=True,encoding='utf-8')
