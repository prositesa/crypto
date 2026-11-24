"""Apply only measured simple public deltas and the three exact legacy fixture methods."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
worker = root / '.cache/p5-workers/public-closure'
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/p5-public-closure-20261124'
delivery = canon / '.cache/integration/p6-phase-join-01a20b61/p5-public-closure-v3'
comparison = json.loads((area / 'input-comparison.json').read_text(encoding='utf-8'))
spec = importlib.util.spec_from_file_location('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
assert guard.git(worker, 'rev-parse', 'HEAD') == 'f18795715d37c6c7e41c5d64eb71ffd055b1c4d1'
assert not guard.git(worker, 'status', '--porcelain')
owned = set(comparison['rows']) | {'tests/unit/service/test_server.py'}
assert 'tests/hardening/h3/test_write_paths.py' not in owned
assert 'src/trader/sys/service/server.py' not in owned
protected_server = hashlib.sha256((worker / 'src/trader/sys/service/server.py').read_bytes()).hexdigest()
assert protected_server == 'f50194f237cfd348a53f202ef786707b9041def2642abc506fef4acf98c5b30a'
for path, row in comparison['rows'].items():
    candidate = worker / path
    assert candidate.resolve().is_relative_to(worker.resolve())
    try:
        before = candidate.read_bytes()
    except FileNotFoundError:
        before = None
    assert (None if before is None else hashlib.sha256(before).hexdigest()) == row['current_sha256']
    assert row['action'] in {'already_equal', 'simple_delta', 'new_file'}
    raw = (area / 'input-bytes' / (path.replace('/', '__') + '.incoming.txt')).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == row['incoming_sha256']
    if before != raw:
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_bytes(raw)

fake_path = worker / 'tests/unit/service/test_server.py'
before_fake = fake_path.read_bytes()
(area / 'FakePublicHub.before.py.txt').write_bytes(before_fake)
source = before_fake.decode('utf-8')
parsed_before = ast.parse(source)
fake, = [node for node in parsed_before.body if isinstance(node, ast.ClassDef) and node.name == 'FakePublicHub']
added_names = {'trade_universe', 'trade_detail', 'borrow_trade_detail'}
assert not added_names & {node.name for node in fake.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)}
snippet = (delivery / 'FakePublicHub-PUBLIC-ONLY-methods.py.txt').read_text(encoding='utf-8')
first_method = snippet.index('    def trade_universe(')
methods = snippet[first_method:].rstrip() + '\n'
supplied, = ast.parse('class Supplied:\n' + methods).body
assert {node.name for node in supplied.body} == added_names
lines = source.splitlines(keepends=True)
lines.insert(fake.end_lineno, '\n' + methods)
source = ''.join(lines)
anchor = 'from trader.sys.service import server\n'
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + 'from trader_domain import trade_display as td\n', 1)
parsed_after = ast.parse(source)
after_fake, = [node for node in parsed_after.body if isinstance(node, ast.ClassDef) and node.name == 'FakePublicHub']
actual_added = [node for node in after_fake.body if isinstance(node, ast.FunctionDef) and node.name in added_names]
assert [ast.dump(node) for node in actual_added] == [ast.dump(node) for node in supplied.body]
after_fake.body = [node for node in after_fake.body if node not in actual_added]
parsed_after.body = [node for node in parsed_after.body if not (isinstance(node, ast.ImportFrom) and node.module == 'trader_domain' and [(x.name,x.asname) for x in node.names] == [('trade_display','td')])]
assert ast.dump(parsed_before) == ast.dump(parsed_after), 'Unleased legacy/private test AST changed'
fake_path.write_text(source, encoding='utf-8', newline='\n')
assert hashlib.sha256((worker / 'src/trader/sys/service/server.py').read_bytes()).hexdigest() == protected_server
changed_raw = guard.runner(['git','-C',str(worker),'status','--porcelain=v1','-z','--untracked-files=all']).stdout
changed = changed_raw.decode('utf-8').split('\0')
assert all(not line or (len(line) > 3 and line[2] == ' ' and line[0] not in 'RC') for line in changed)
names = {line[3:] for line in changed if line}
assert names <= owned, sorted(names - owned)
for path in names:
    ast.parse((worker / path).read_bytes(), filename=path)
proof = {'status':'CONTEXTUAL_PUBLIC_CLOSURE_SOURCE_ADOPTED_NOT_RUNTIME',
         'base':'45eaf1ad8078d0a668def4924f95ed7f54f3b7f0','claim':'f18795715d37c6c7e41c5d64eb71ffd055b1c4d1',
         'changed_paths': sorted(names), 'already_equal_paths':[p for p,r in comparison['rows'].items() if r['action']=='already_equal'],
         'incoming_matches':{p:hashlib.sha256((worker/p).read_bytes()).hexdigest()==r['incoming_sha256'] for p,r in comparison['rows'].items()},
         'unleased_tracked_and_untracked_changes':[], 'server_sha256':protected_server,
         'FakePublicHub_original_module_AST_held_except_three_methods_and_td_import':True,
         'source_SHA256':{p:hashlib.sha256((worker/p).read_bytes()).hexdigest() for p in names},
         'H3_active_owner_untouched':True,'runtime':'UNRUN','phase_acceptance':False}
(area / 'adoption-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'changed_paths':len(names),'all40incoming_exact':all(proof['incoming_matches'].values()),'private_legacy_AST_held':True,'runtime':False}))
