from pathlib import Path
import ast
from decimal import Decimal
from functools import cache
import gzip
import hashlib
import json
from typing import cast

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-system-settings'
Q = Path(__file__).parent
REL = 'tests/unit/service/test_native_paper_order_records.py'


def selected(path, names, namespace):
    source = path.read_text(encoding='utf-8')
    tree = ast.parse(source)
    definitions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in definitions} == set(names)
    future = ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0)
    module = ast.fix_missing_locations(ast.Module(body=[future, *definitions], type_ignores=[]))
    exec(compile(module, '<HOST_PURE_FIXTURE_DATA_ONLY>', 'exec'), namespace)
    return hashlib.sha256(ast.dump(module, include_attributes=False).encode()).hexdigest()


# Actual selected pure fixture function bodies, in explicit stdlib/DATA namespaces.
# No tests or product modules, no fake platform, Store, Runtime, Source, or Clock.
rest = {'DATA_DIR': W / 'tests/unit/binance_market/rest_data'}
selected(W / 'tests/unit/binance_market/rest_support.py', ['raw_body'], rest)
arrays = {'DATA_DIR': W / 'tests/unit/binance_market/data', 'gzip': gzip, 'json': json, 'cache': cache}
selected(W / 'tests/unit/binance_market/support.py', ['load_mark_arrays'], arrays)
namespace = {'json': json, 'Decimal': Decimal, 'cast': cast, 'raw_body': rest['raw_body'],
             'load_mark_arrays': arrays['load_mark_arrays']}
body_hash = selected(W / REL, ['_declared_universe_payloads', '_expanded_universe_frames',
                              '_declared_universe_rest_rows'], namespace)
peer = {'json': json, 'HOUR_MS': 3_600_000}
selected(W / 'tests/unit/ctl/test_market_loopback_hub.py', ['synthetic_frame', 'synthetic_frames'], peer)
captured = json.loads(next(iter(arrays['load_mark_arrays']().values())))['data'][0]
now, counter = captured['E'], 3  # DATA sample only, never a fresh/native clock cut.
universe = namespace['_declared_universe_payloads'](now)
base_top = peer['synthetic_frame']('!bookTicker', now, counter)
base_mark = peer['synthetic_frame']('!markPrice@arr@1s', now, counter)
out = namespace['_expanded_universe_frames']([base_top, base_mark], now, counter, universe)
assert out[0] == base_top
tops = [json.loads(x)['data'] for x in out if json.loads(x)['stream'] == '!bookTicker']
mark_frame = next(json.loads(x) for x in out if json.loads(x)['stream'] == '!markPrice@arr@1s')
marks = mark_frame['data']
assert len(tops) == 61 and len(marks) == 61
assert json.dumps(marks[0]) == json.dumps(json.loads(base_mark)['data'][0])
expected = {('BTCUSDT', 1), *universe}
assert {(x['s'], x['st']) for x in tops} == expected
assert {(x['s'], x['st']) for x in marks} == expected
assert len({(x['s'], x['st']) for x in tops}) == len(tops)
assert len({(x['s'], x['st']) for x in marks}) == len(marks)
top_map = {(x['s'], x['st']): x for x in tops}
mark_map = {(x['s'], x['st']): x for x in marks}
deviations = []
rows_by_segment = []
for label, tag in (('fapi', 1), ('dapi', 2)):
    document = json.loads(rest['raw_body'](f'exchange_info_{label}.json'))
    active = [x for x in document['symbols'] if x.get('status', x.get('contractStatus')) == 'TRADING']
    rows_by_segment.append({'segment': label, 'active_count': len(active)})
    for row in active:
        top, mark = top_map[row['symbol'], tag], mark_map[row['symbol'], tag]
        filters = {x['filterType']: x for x in row['filters']}
        tick = Decimal(filters['PRICE_FILTER']['tickSize'])
        bid, ask, price = Decimal(top['b']), Decimal(top['a']), Decimal(mark['p'])
        assert bid > 0 and bid < ask and Decimal(top['B']) > 0 and Decimal(top['A']) > 0
        assert bid % tick == 0 and ask % tick == 0
        assert bid >= Decimal(filters['PRICE_FILTER']['minPrice'])
        assert ask <= Decimal(filters['PRICE_FILTER']['maxPrice'])
        assert type(top['E']) is int and top['E'] == top['T'] == now
        assert mark['E'] == now and mark['st'] == tag
        if row['symbol'] != 'BTCUSDT':
            assert top['ps'] == row['pair']
            assert top['B'] == top['A'] == filters['LOT_SIZE']['minQty']
            assert mark['T'] == 0 or mark['T'] > now
        deviations.append(abs((bid + ask) / 2 - price) / price * 10000)
    for kind, stem in (('top', 'book_tickers'), ('mark', 'premium_index')):
        originals = json.loads(rest['raw_body'](f'{stem}_{label}.json'))
        result = namespace['_declared_universe_rest_rows'](originals, universe, tag, kind, counter, now)
        actual = {x['symbol']: x for x in result}
        assert len(actual) == len(result)
        for record in active:
            symbol = record['symbol']
            if (symbol, tag) == ('BTCUSDT', 1):
                original = next(x for x in originals if x['symbol'] == symbol)
                assert json.dumps(actual[symbol]) == json.dumps(original)
                continue
            top, mark = top_map[symbol, tag], mark_map[symbol, tag]
            row = actual[symbol]
            assert row['pair'] == record['pair'] and row['time'] == now
            if kind == 'top':
                assert (row['bidPrice'], row['bidQty'], row['askPrice'], row['askQty'], row['lastUpdateId']) == (
                    top['b'], top['B'], top['a'], top['A'], top['u'])
            else:
                assert (row['markPrice'], row['indexPrice'], row['lastFundingRate'], row['nextFundingTime']) == (
                    mark['p'], mark['i'], mark['r'], mark['T'])

# Two actual emitter counter dictionaries model two external peer connections.
# Execute only the new DATA wrapper's exact AST; no native owner is constructed.
tree = ast.parse((W / REL).read_text(encoding='utf-8'))
context = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_declared_native_streams')
wrapper = next(n for n in context.body if isinstance(n, ast.FunctionDef) and n.name == 'frames')
wrapper_scope = {'original_frames': peer['synthetic_frames'], 'wire_counter': [0],
                 '_expanded_universe_frames': namespace['_expanded_universe_frames'], 'universe': universe}
exec(compile(ast.fix_missing_locations(ast.Module(body=[wrapper], type_ignores=[])), '<HOST_PEER_WRAPPER_DATA_ONLY>', 'exec'), wrapper_scope)
first, second = {}, {}
observed = []
for counters, offset in ((first, 0), (second, 200), (first, 400)):
    wires = wrapper_scope['frames'](['!bookTicker'], now + offset, counters)
    non_btc = [json.loads(w)['data'] for w in wires if json.loads(w)['data']['s'] != 'BTCUSDT']
    assert len(non_btc) == 60
    observed.append([row['u'] - universe[row['s'], row['st']][0]['u'] for row in non_btc])
assert observed == [[1] * 60, [2] * 60, [3] * 60]
assert wrapper_scope['wire_counter'] == [3]
wrapper_scope['frames'](['!markPrice@arr@1s', 'unknown@input'], now + 600, {})
assert wrapper_scope['wire_counter'] == [3]

result = {
    'grade': 'HOST_PURE_SYNTHETIC_DATA_PREFLIGHT_ONLY_NOT_NATIVE_OR_AUTHORITY',
    'function_ast_sha256': body_hash,
    'test_source_sha256': hashlib.sha256((W / REL).read_bytes()).hexdigest(),
    'selected_functions': ['_declared_universe_payloads', '_expanded_universe_frames', '_declared_universe_rest_rows'],
    'namespaces': 'stdlib and actual fixture DATA loader function bodies only; NO product/test-module imports, NO Store/Source/Runtime/Clock shape',
    'data_sample_time': 'original captured E; no actual live/native freshness asserted',
    'segments': rows_by_segment, 'emitted_top_frames': len(tops), 'emitted_mark_rows': len(marks),
    'checks': ['all61 original symbols/tags, no duplicates', 'nonBTC actual contract pair/minimum-lot liquidity',
               'all top prices positive/on originaltick/within originalbounds',
               'BTC topwire exactbytes and markrow canonical JSON unchanged',
               'BTC original REST row JSON unchanged for bothroutes',
               'new60 REST prices/quantity/updateIDs/rate/horizon match same synthetic wire scenario',
               'no callerintent quantity/capital/leverage/policy/budget changes'],
    'max_mid_deviation_bps_including_original_BTC': str(max(deviations)),
    'multi_peer_consistency': 'exact newwrapper AST: two original peer counterdicts reset independently, new60 sharedsequence advances1/2/3; mark-only/unknown nonemission never advances booksequence; originalBTC emitter counter unmodified',
    'wrapper_ast_sha256': hashlib.sha256(ast.dump(wrapper, include_attributes=False).encode()).hexdigest(),
    'boundary': 'original BinanceStreamDecoder schema preflight is authored in fixture for native execution; NOT executed on HOST and never a native reception or approval. Root original failedgenuineONE remains necessary.',
}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(Q / 'HOST_PEER_DATA_PREFLIGHT_V2.json').write_bytes(raw)
print(json.dumps({'sha256': hashlib.sha256(raw).hexdigest(), 'tops': len(tops), 'marks': len(marks), 'segments': rows_by_segment}))
