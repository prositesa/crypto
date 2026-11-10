import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

w = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/si8-root-pair-client')
b = Path(__file__).parent
base = '2ab432a65a23dc9fb0f77b55489b8b9e5380c4c8'
paths = ['src/trader_safebox/approve/pairing.py', 'tests/safebox/approve/test_pairing.py', 'tests/safebox/approve/test_pairing_root_reference.py']
def tree(raw):
    return ast.parse(raw.decode('utf-8'))
def nodes(t):
    return {n.name:n for n in ast.walk(t) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
def dump(n):
    return ast.dump(n, include_attributes=False)
old = tree(subprocess.check_output(['git','show',base+':'+paths[0]],cwd=w))
new = tree((w/paths[0]).read_bytes())
o,n = nodes(old),nodes(new)
changed = [name for name in o if dump(o[name]) != dump(n[name])]
assert set(changed) == {'list_root','approve_root','reject_root'}
for name in ('approve_root','reject_root'):
    inverse = copy.deepcopy(n[name])
    inverse.body.pop(0)
    assert dump(inverse) == dump(o[name])
assert dump(o['_decide']) == dump(n['_decide'])
ot = nodes(tree(subprocess.check_output(['git','show',base+':'+paths[1]],cwd=w)))
nt = nodes(tree((w/paths[1]).read_bytes()))
test_changes = [name for name in ot if dump(ot[name]) != dump(nt[name])]
assert test_changes == ['test_start_status_approve_and_finish_store_only_the_hash_of_each_token']
tests = tree((w/paths[2]).read_bytes())
selectors = [paths[2]+'::'+x.name for x in tests.body if isinstance(x,ast.FunctionDef) and x.name.startswith('test_')]
for x in ast.walk(tests):
    if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr == 'parametrize':
        assert ast.literal_eval(x.args[0]) != 'request'
packet = {'format':'uid.si8.root-reference-source-wip.v1','base':base,'status':'SOURCE_STATIC_GREEN_TESTS_UNRUN_ROOT_OWNS_COMMIT','files':{p:hashlib.sha256((w/p).read_bytes()).hexdigest() for p in paths},'changed_old_functions':changed,'all_other_old_function_ast_exact':True,'legacy_approve_reject_tail_inverse':True,'old_decide_literal_ast_exact':True,'existing_test_changed_only':test_changes,'selectors':selectors,'cases':11,'reserved_request':False,'checks':{'ruff3':0,'format3':0,'mypy3':0},'new_test_db_wait':'tests.support.journal_wait.FUNCTIONAL_JOURNAL_WAIT_MS=30000; PRAGMA only test connection','native_pytest_pg_run':False,'source_or_HF_committed':False,'new_semantics':'_conditional_root holds original lock, BEGIN IMMEDIATE then actual clock, exact row/code/state/unexpired SELECT and UPDATE rowcount1; no fallback','known_scope':'Root-only expected_ref; pending/view/web/_decide old bodies held. Client daemon-generation/protocol custody remains Root-owned.'}
(b/'UID_PAIR_REFERENCE_SOURCE_PACKET.json').write_text(json.dumps(packet,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(b/'UID_PAIR_REFERENCE_SOURCE.patch').write_bytes(subprocess.check_output(['git','diff','--',*paths[:2]],cwd=w))
print(json.dumps(packet,indent=2))
