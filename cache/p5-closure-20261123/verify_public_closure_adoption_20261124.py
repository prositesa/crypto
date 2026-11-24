"""Verify the staged integration after preserving raw NUL porcelain columns."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
worker = root / '.cache/p5-workers/public-closure'
area = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-public-closure-20261124')
comparison = json.loads((area/'input-comparison.json').read_text(encoding='utf-8'))
sp = importlib.util.spec_from_file_location('g',root/'.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(sp)
sp.loader.exec_module(guard)
assert guard.git(worker,'rev-parse','HEAD') == 'f18795715d37c6c7e41c5d64eb71ffd055b1c4d1'
owned = set(comparison['rows']) | {'tests/unit/service/test_server.py'}
raw = guard.runner(['git','-C',str(worker),'status','--porcelain=v1','-z','--untracked-files=all']).stdout
(area/'source-status.raw').write_bytes(raw)
rows = [line for line in raw.decode('utf-8').split('\0') if line]
assert all(len(line)>3 and line[2]==' ' and line[0] not in 'RC' for line in rows)
names = {line[3:] for line in rows}
assert names <= owned, sorted(names-owned)
for path,row in comparison['rows'].items():
    assert hashlib.sha256((worker/path).read_bytes()).hexdigest()==row['incoming_sha256']
before = ast.parse((area/'FakePublicHub.before.py.txt').read_bytes())
after = ast.parse((worker/'tests/unit/service/test_server.py').read_bytes())
fake, = [node for node in after.body if isinstance(node,ast.ClassDef) and node.name=='FakePublicHub']
methods = {'trade_universe','trade_detail','borrow_trade_detail'}
added = [node for node in fake.body if isinstance(node,ast.FunctionDef) and node.name in methods]
assert len(added)==3
fake.body=[node for node in fake.body if node not in added]
after.body=[node for node in after.body if not (isinstance(node,ast.ImportFrom) and node.module=='trader_domain' and [(a.name,a.asname) for a in node.names]==[('trade_display','td')])]
assert ast.dump(before)==ast.dump(after)
server_sha=hashlib.sha256((worker/'src/trader/sys/service/server.py').read_bytes()).hexdigest()
assert server_sha=='f50194f237cfd348a53f202ef786707b9041def2642abc506fef4acf98c5b30a'
for name in names:
    ast.parse((worker/name).read_bytes(),filename=name)
proof={'status':'CONTEXTUAL_PUBLIC_CLOSURE_SOURCE_ADOPTED_NOT_RUNTIME','base':'45eaf1ad8078d0a668def4924f95ed7f54f3b7f0',
       'claim':'f18795715d37c6c7e41c5d64eb71ffd055b1c4d1','changed_paths':sorted(names),
       'already_equal_paths':[p for p,r in comparison['rows'].items() if r['action']=='already_equal'],
       'all40_incoming_exact':True,'unleased_tracked_and_untracked_changes':[],
       'FakePublicHub_original_module_AST_held_except_three_methods_and_td_import':True,
       'server_sha256':server_sha,'H3_active_owner_untouched':True,
       'source_SHA256':{p:hashlib.sha256((worker/p).read_bytes()).hexdigest() for p in names},
       'runtime':'UNRUN','phase_acceptance':False}
(area/'adoption-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
(area/'preparation-refusals.json').write_text(json.dumps({
    'source_writes_outside_lease':False,'product_import_or_runtime':False,
    'refusals':[{'kind':'ZIP_MEMBER_LAYOUT','actual':'source/ and base6b/ prefixes','fix':'Explicit member-prefix and hash checks before adoption'},
                {'kind':'RAW_GIT_PORCELAIN','actual':'generic text helper strips leading first-status whitespace','fix':'Raw --porcelain=v1 -z bytes, status-column guard and exact owned-path check'}]},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'changed_paths':len(names),'all40_incoming_exact':True,'legacy_AST_held':True,'unleased_changes':[]}))
