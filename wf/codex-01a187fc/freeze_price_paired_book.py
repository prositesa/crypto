from pathlib import Path
from decimal import Decimal
from types import SimpleNamespace
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/peer-transport-v1/paired-book-v1'
base = '0fc2a47b067be0d285c18d8cddfd5f4de6d46de6'
file = 'tests/unit/service/test_native_paper_contract_prices.py'
def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)
assert git('rev-parse', 'HEAD').decode().strip() == base
old = git('show', f'{base}:{file}').decode('utf-8')
new = (W / file).read_text(encoding='utf-8')
before, after = ast.parse(old), ast.parse(new)
def assertions(tree: ast.AST) -> list[str]:
    return [ast.dump(n, include_attributes=False) for n in sorted((x for x in ast.walk(tree) if isinstance(x, ast.Assert)), key=lambda x: (x.lineno, x.col_offset))]
old_asserts, new_asserts = assertions(before), assertions(after)
assert len(old_asserts) == 93 and len(new_asserts) == 94
position = 0
for value in new_asserts:
    if position < len(old_asserts) and value == old_asserts[position]:
        position += 1
assert position == len(old_asserts)
assert git('diff', '--numstat', base, '--', file).decode().split()[1] == '0'
subprocess.run(['git', 'diff', '--exit-code', base, '--', 'src'], cwd=W, check=True)

names = {'_depth_snapshot', '_depth_frame', '_align_peer_book_tops'}
nodes = [n for n in after.body if isinstance(n, ast.FunctionDef) and n.name in names]
assert len(nodes) == 3
namespace = {'Decimal': Decimal, 'json': json, 'BTC': SimpleNamespace(symbol='BTCUSDT'), 'DEPTH': 'btcusdt@depth@100ms', 'BOOK_BASE': 10000}
exec(compile(ast.Module(body=nodes, type_ignores=[]), '<exact-external-book-data>', 'exec'), namespace)
snapshot = namespace['_depth_snapshot'](1000)
assert snapshot['lastUpdateId'] == 10000
for side, descending in [('bids', True), ('asks', False)]:
    levels = snapshot[side]
    assert len(levels) == 100 and all(Decimal(q) > 0 for _p, q in levels)
    prices = [Decimal(p) for p, _q in levels]
    assert prices == sorted(prices, reverse=descending)
    assert all(p % Decimal('0.10') == 0 for p in prices)
assert snapshot['bids'][0] == ['82784.30', '6.401']
assert snapshot['asks'][0] == ['82784.40', '5.654']
for counter in range(1, 5):
    depth = json.loads(namespace['_depth_frame'](1000 + counter, counter))
    assert depth['stream'] == namespace['DEPTH']
    assert (depth['data']['U'], depth['data']['u'], depth['data']['pu']) == (10000 + counter, 10000 + counter, 9999 + counter)
    assert depth['data']['b'] == [] and depth['data']['a'] == []
    top = json.dumps({'stream': '!bookTicker', 'data': {'u': 99999, 'b': '82784.30', 'B': '6.401', 'a': '82784.40', 'A': '5.654'}})
    raw = [top, json.dumps(depth)]
    assert namespace['_align_peer_book_tops'](raw, {}) is raw
    aligned = namespace['_align_peer_book_tops'](raw, {namespace['DEPTH']: counter})
    assert json.loads(aligned[0])['data']['u'] == depth['data']['u']
    assert aligned[1] == raw[1]
host = {'grade': 'EXACT_HELPER_AST_EXTERNAL_DATA_ONLY', 'levels_each': 100, 'contiguous_sequences': 4, 'top_matches_each_connection_own_depth': True, 'no_product_or_test_imports_no_native_authority': True}
(Q / 'HOST_BOOK_DATA.json').write_text(json.dumps(host, indent=2) + '\n', encoding='utf-8')
proof = {'base': base, 'grade': 'SOURCE_STATIC_AND_HOST_DATA_ONLY_NATIVE_UNRUN', 'product_bytes_unchanged': True, 'all_93_original_assertions_ordered_exact': True, 'new_assertions': 1, 'whole_module_additions_only': True, 'external_data_change': 'full 100-level REST snapshot+contiguous per-feed BTC depth; top ID aligns only to same connection depth counter. Original real decoder/book synchronizer/view used, wait for actual book before age/future guard.', 'original_age4s_history_priceprotect_and_all_financial_oracles_held': True, 'metadata_delta': 'max8 allocation Code-site counts independent of lost weak join; explicitly not unclosed object identity. Original lifetime monitor/resource behavior unchanged.', 'host_actual_stdlib_3': 'HOST_API.json current exact helper passed healthy/exception/two-loop controls', 'preparation_failures': 'Initial new ruff loop-target/line-format errors fixed before source readiness; no failed native relabelled.', 'test_sha256': hashlib.sha256((W/file).read_bytes()).hexdigest()}
(Q / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
lesson = '- Before asserting an age/future refusal in a real PaperMarket lifecycle, establish every earlier exact listing/book prerequisite through the genuine external REST/WS producers. Keep snapshot/depth/ticker counters coherent per connection; a missing-book refusal does not prove the intended age rule. Preserve the original freshness limit, raw price lineage, and negative oracle.\n'
agents = W / 'AGENTS.md'
b = agents.read_bytes()
s = b.decode('utf-8')
marker = '## 5. Before you stop (or when a usage limit is near)'
assert marker in s and agents.read_bytes() == b
if lesson not in s:
    agents.write_bytes(s.replace(marker, lesson + '\n' + marker, 1).encode('utf-8'))

h = W / 'docs/HANDOFF.md'
b = h.read_bytes()
s = b.decode('utf-8')
utc = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: Price167 SAMEbranch pairedbook testfixture Source/static1/HOST exact3DATAhelpers andactual3stdlib API GREEN. Previous0fc ageguard was NOTreached: actualearlierlisting/book guard (initial diffinterpretation corrected/preserved), existingpeerhadnoBTCdepth producer. Now external100levelREST+contiguousdepth+sameconnectionticker DATA and genuinebookwait only; product3b/allold93asserts/4sage/history/priceProtect/financialoracles unchanged. Bounded8allocationCode-sitecounts added independentlyoflostweakjoin, noid/fd ownerguess/resourceclose/GC/suppression. CurrentPG thenfailedONE, sevenuncollected/socket/default/finaltrain/full5/6OPEN. Evidence peer-transport-v1/paired-book-v1/SOURCE_PROOF.json. Root owns next native; noREADY.'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry + '\n', 1)
rows = s.splitlines(keepends=True)
for i, row in enumerate(rows):
    if row.startswith('| P5 native raw1m contract-price publication |'):
        cells = row.split('|'); assert len(cells) == 5
        cells[3] = ' SAME167 pairedbook fixture/source-only static1/HOST DATA+stdlib3 GREEN; product3b/all93oldasserts held. Actual0fc RED earlier missingbook/transport UNKNOWN retained. CurrentPG thenfailedONE; sevenuncollected/default/full5/6/deploy OPEN. '
        rows[i] = '|'.join(cells)
assert h.read_bytes() == b
h.write_bytes(''.join(rows).encode('utf-8'))
subprocess.run(['git', 'add', file, 'AGENTS.md', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'Supply coherent external book data before native price age assertions'], cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
subprocess.run(['git', 'push', 'origin', 'codex/p5-native-contract-price'], cwd=W, check=True)
(Q / 'FROZEN.json').write_text(json.dumps({'head': head, 'test_sha256': proof['test_sha256'], 'product': '3b8f02efff687dfe15846585646ba7504af73121'}, indent=2)+'\n', encoding='utf-8')
print('FROZEN', head)
