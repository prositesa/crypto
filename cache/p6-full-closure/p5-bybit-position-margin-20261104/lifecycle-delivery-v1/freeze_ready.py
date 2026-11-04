from pathlib import Path
import ast
import difflib
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
sha = lambda data: hashlib.sha256(data).hexdigest()
dump = lambda value: (json.dumps(value, indent=2, ensure_ascii=True) + '\n').encode('utf-8')
assert not (out / 'SOURCE_READY.json').exists()
names = ['src/trader/adapters/base/sbox_verbs.py', 'src/trader/adapters/base/user_stream.py',
         'tests/unit/adapters/test_stream_delivery_lifetime.py']
preflight = json.loads((out / 'PREFLIGHT.json').read_text(encoding='utf-8'))
for name, pin in preflight['pins'].items():
    assert sha((root / name).read_bytes()) == pin, name
checks = json.loads((out / 'ruff-fourth.json').read_text(encoding='utf-8'))
assert all(row['exit'] == 0 for row in checks)
assert json.loads((out / 'mypy-fourth.json').read_text(encoding='utf-8'))['exit'] == 0
files, proof, patches, total = {}, {}, [], 0
for name in names:
    raw = (out / 'files' / name).read_bytes()
    old = (out / 'originals' / name).read_bytes() if (out / 'originals' / name).exists() else b''
    before, after = old.decode('utf-8').splitlines(True), raw.decode('utf-8').splitlines(True)
    changed = sum(line[:2] in ('+ ', '- ') for line in difflib.ndiff(before, after))
    total += changed
    files[name] = {'sha256': sha(raw), 'before_sha256': sha(old) if old else None,
                   'changed_lines': changed, 'lines': len(after)}
    patches.extend(difflib.unified_diff(before, after, fromfile=name, tofile=name))
    def functions(data):
        tree = ast.parse(data.decode('utf-8'))
        result = {}
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                for fn in node.body:
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        result[node.name + '.' + fn.name] = ast.dump(fn)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[node.name] = ast.dump(node)
        return result
    lhs, rhs = functions(old), functions(raw)
    assert all(key in rhs for key in lhs)
    proof[name] = {'changed_functions': [key for key in lhs if lhs[key] != rhs[key]],
                   'unchanged_functions': [key for key in lhs if lhs[key] == rhs[key]],
                   'new_functions': [key for key in rhs if key not in lhs]}
test_tree = ast.parse((out / 'files' / names[-1]).read_text(encoding='utf-8'))
selectors = [names[-1] + '::' + node.name for node in test_tree.body
             if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]
for node in ast.walk(test_tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        assert isinstance(node.args[0], ast.Constant)
        assert 'request' not in str(node.args[0].value).replace(' ', '').split(',')
proof['selectors'] = selectors
proof['reserved_request_literal'] = 'NONE (no parametrize)'
proof['canonical_pins_unchanged_after_static'] = True
proof['old_tests'] = 'No existing test edited; original Bybit stream_support and stream input pins retained.'
(out / 'PROOF.json').write_bytes(dump(proof))
(out / 'candidate.patch').write_bytes(''.join(patches).encode('utf-8'))
ready = {'status': 'SOURCE_READY_NATIVE_UNRUN', 'claim': 'ROOT main88046af before edits',
         'goal': 'Opaque delivery provenance across queued relay boundaries and buffered releases',
         'files': files, 'actual_changed_lines': total,
         'CORE400': '304 source/test diff; final ROOT tracked coordination and integrated diff still to measure',
         'api': 'RelayedUserStream.delivery_token and delivery_current(token); HubSubscription lifetime/revision/dequeued_revision metadata. No exchange permission.',
         'new_selectors': selectors, 'new_case_count': len(selectors),
         'static': 'Ruff+format3 GREEN; strict mypy3 GREEN on candidate shadow. First two Ruff failures and first mypy failure preserved.',
         'preserved_failures': ['ruff-first.json', 'ruff-second.json', 'mypy-third.log'],
         'native_by_author': False,
         'pending': ['ROOT real native races and existing adapter stream scopes, identity/review/gates',
                     'Bybit actual per-event account-read composition is a separate dependent goal',
                     'No full B2, Phase5/6 or runtime/deployment acceptance'],
         'artifacts': {name: sha((out / name).read_bytes()) for name in
                       ['PREFLIGHT.json', 'PROOF.json', 'candidate.patch', 'ruff-fourth.json',
                        'mypy-fourth.json', 'mypy-fourth.log']}}
assert total == 304
(out / 'SOURCE_READY.json').write_bytes(dump(ready))
print(json.dumps({'SOURCE_READY': sha((out / 'SOURCE_READY.json').read_bytes()),
                  'changed_lines': total, 'files': files, 'selectors': selectors}))
