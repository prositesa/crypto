from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-market-stream'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'early-market-producer-current-readonly-v1'
H = 'bee1fdcffb66d59313ff56eb0e9c705226a266b7'
DENIED = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
names = [
    'src/trader/marketdata/session.py', 'src/trader/marketdata/state.py',
    'src/trader/marketdata/events.py', 'src/trader/marketdata/candle_store.py',
    'src/trader/marketdata/publisher.py', 'src/trader/marketdata/ingest.py',
    'src/trader_domain/market_models.py', 'src/trader_domain/market_quality.py',
    'src/trader_domain/order_book.py', 'src/trader_domain/market_ports.py',
]


def git(*args):
    return subprocess.check_output(['git', '-C', str(W), *args])


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert git('rev-parse', 'HEAD').decode().strip() == H
meta = git('ls-tree', '-r', '-z', H)
tree = {}
for record in meta.split(b'\0'):
    if not record:
        continue
    mode_type_oid, path = record.split(b'\t', 1)
    mode, kind, oid = mode_type_oid.decode().split()
    assert oid != DENIED
    tree[path.decode('utf-8')] = {'mode': mode, 'type': kind, 'oid': oid}
E.mkdir(exist_ok=False)
(E / 'PREPARATION_REFUSAL.json').write_text(json.dumps({
    'status': 'READONLY_AST_COMMAND_SYNTAX_REFUSAL_BEFORE_SOURCE_ACCESS',
    'cause': 'Literal backslash-n in python -c argument; replaced with this UTF-8 file script.',
    'source_changed': False, 'product_or_tests_executed': False,
}, indent=2) + '\n', encoding='utf-8')
result = {'at': datetime.datetime.now(datetime.UTC).isoformat(),
          'status': 'READONLY_AST_INVENTORY_NOT_SOURCE_OR_RUNTIME_ACCEPTANCE',
          'head': H, 'metadata_count': len(tree), 'protected_oid_absent_before_source_read': True,
          'authority': 'Linux L12 586-623, Amendment2 749-760 and Amendment4 770-776; same 614a85c0 plan.',
          'items': {}}
for name in names:
    item = tree[name]
    assert item['type'] == 'blob' and item['mode'] == '100644'
    raw = (W / name).read_bytes()
    committed = git('cat-file', 'blob', item['oid'])
    assert committed == raw
    module = ast.parse(raw.decode('utf-8'))
    classes = {}
    for c in [n for n in module.body if isinstance(n, ast.ClassDef)]:
        classes[c.name] = {
            'line': c.lineno,
            'fields': [ast.unparse(n) for n in c.body if isinstance(n, ast.AnnAssign)],
            'public_methods': {n.name: n.lineno for n in c.body
                               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                               and not n.name.startswith('_')},
        }
    result['items'][name] = {**item, 'sha256': sha(raw), 'bytes': len(raw), 'classes': classes}
assert git('rev-parse', 'HEAD').decode().strip() == H
for name, item in result['items'].items():
    assert sha((W / name).read_bytes()) == item['sha256']
raw = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
(E / 'AST_INVENTORY.json').write_bytes(raw)
print('INVENTORY_SHA256', sha(raw))
for name, item in result['items'].items():
    print(name)
    for cname, value in item['classes'].items():
        print(cname, 'FIELDS', value['fields'], 'PUBLIC', value['public_methods'])
