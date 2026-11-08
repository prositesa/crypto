"""Author source preparation only; never imports tests/product or runs native."""
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
from datetime import datetime, timezone

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-system-startup-recovery'
Q = Path(__file__).parent
BASE = '019ac227b41fe175393f8f98742cf117c83bb11f'
FILES = [
    'src/trader/execution/engine.py',
    'src/trader/sys/service/oms_runtime.py',
    'src/trader/sys/service/order_records.py',
    'tests/unit/service/test_system_startup_recovery.py',
]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args])

def dump(node):
    return ast.dump(node, include_attributes=False)

def nodes(tree, prefix=''):
    result = {}
    for child in tree.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + child.name
            if not isinstance(child, ast.ClassDef):
                result[name] = child
            result.update(nodes(child, name + '.'))
    return result

expected = {
    FILES[0]: {'ExecEngine.__init__', 'ExecEngine.bind_async_settlement', 'ExecEngine._resume_system'},
    FILES[1]: {
        'AsyncOmsRuntime.__init__', 'AsyncOmsRuntime._order', 'AsyncOmsRuntime._ports',
        'AsyncOmsRuntime._reap', 'AsyncOmsRuntime.bind_engine', 'AsyncOmsRuntime.enter_system',
        'AsyncOmsRuntime.leave', 'AsyncOmsRuntime.check_available',
    },
    FILES[2]: set(), FILES[3]: set(),
}
packet = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'owner': '/root/recon_takeover / win-naji',
    'grade': 'AUTHOR_AST_STATIC_PREPARATION_NOT_INDEPENDENT_REVIEW_OR_NATIVE',
    'base_product': BASE,
    'claim_head': git('rev-parse', 'HEAD').decode().strip(),
    'proposal_sha256': '8d96c969304c432b661486e7e4838d674755bf9170df4d3497f213e61f7767e9',
    'product_and_test_files': {},
    'original_nodes': {},
}
trees = {}
for path in FILES:
    before = git('show', BASE + ':' + path)
    after = (WT/path).read_bytes()
    old = ast.parse(before.decode('utf-8'))
    new = ast.parse(after.decode('utf-8'))
    oldnodes, newnodes = nodes(old), nodes(new)
    changed = {n for n in oldnodes if n in newnodes and dump(oldnodes[n]) != dump(newnodes[n])}
    deleted = sorted(set(oldnodes) - set(newnodes))
    assert not deleted, (path, deleted)
    assert changed == expected[path], (path, changed)
    packet['product_and_test_files'][path] = {'before_sha256': sha(before), 'after_sha256': sha(after)}
    packet['original_nodes'][path] = {
        'old_count': len(oldnodes), 'exact_count': len(oldnodes) - len(changed),
        'changed': sorted(changed), 'deleted': deleted,
        'new': sorted(set(newnodes) - set(oldnodes)),
        'exact_original_node_digests': {n: sha(dump(v).encode()) for n,v in oldnodes.items() if n not in changed},
    }
    trees[path] = (old, new, oldnodes, newnodes)

# Invert only the four admitted native selector changes/capture, proving the
# complete original SYSTEM reducer/loop/locks/purpose/report body is retained.
old = trees[FILES[0]][2]['ExecEngine._resume_system']
new = copy.deepcopy(trees[FILES[0]][3]['ExecEngine._resume_system'])
captures = [i for i,n in enumerate(new.body) if isinstance(n, ast.Assign) and any(isinstance(x,ast.Tuple) for x in n.targets)]
assert len(captures) == 1
index = captures[0]
assert isinstance(new.body[index+1], ast.If)
del new.body[index:index+2]
keys_index = next(i for i,n in enumerate(new.body) if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id == 'keys' for x in n.targets))
keys = new.body.pop(keys_index)
assert isinstance(keys.value,ast.IfExp)
loop = new.body[keys_index]
assert isinstance(loop,ast.For) and isinstance(loop.iter,ast.Name) and loop.iter.id == 'keys'
loop.iter = keys.value.body
record = loop.body[1]
assert isinstance(record,ast.Assign) and isinstance(record.value,ast.IfExp)
record.value = record.value.body
locked = loop.body[-1]
assert isinstance(locked,ast.AsyncWith)
state = locked.body[0]
assert isinstance(state,ast.Assign) and isinstance(state.value,ast.IfExp)
state.value = state.value.body
created = locked.body[1]
assert isinstance(created,ast.If) and isinstance(created.body[0],ast.If)
legacy = created.body[0]
assert len(legacy.body) == 1 and len(legacy.orelse) == 1
created.body[0] = legacy.body[0]
assert dump(new) == dump(old)
packet['whole_original_system_loop_inverse_ast_exact'] = True
packet['whole_original_system_loop_ast_sha256'] = sha(dump(old).encode())
packet['legacy_and_primary'] = {
    'AsyncSettlement_whole_AST_exact': dump(next(n for n in trees[FILES[0]][0].body if isinstance(n,ast.ClassDef) and n.name == 'AsyncSettlement')) == dump(next(n for n in trees[FILES[0]][1].body if isinstance(n,ast.ClassDef) and n.name == 'AsyncSettlement')),
    'public_resume_system_exact': True,
    'all_original_NativeOrderRecords_methods_exact': True,
    'original_primary_read_order_exact': True,
    'None_SystemLedger': 'Actual existing PRIMARY builders omit system= at test_order_records.py150/986 and test_app.py950. New binding attaches native recovery only for concrete records + non-None existing ledger; None retains original settlement and original missing-ledger error. Existing test builders untouched.',
    'unknown_system_debt': 'Root explicitly released additive check_available refusal. Original check_local_idle delegates to it. enter_system still never calls check_available; no financialbusy gate on reducing SYSTEM. Physical reap never clears unknown debt.',
}
test_tree = trees[FILES[3]][1]
test_functions = [n for n in test_tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
selectors = []
cases = 0
for node in test_functions:
    params = []
    for dec in node.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr == 'parametrize':
            names = ast.literal_eval(dec.args[0])
            assert 'request' not in [x.strip() for x in names.split(',')]
            params = list(ast.literal_eval(dec.args[1]))
    if params:
        for param in params:
            selectors.append(FILES[3] + '::' + node.name + '[' + str(param) + ']')
        cases += len(params)
    else:
        selectors.append(FILES[3] + '::' + node.name)
        cases += 1
assert len(test_functions) == 6 and cases == 7
packet['literal_selectors'] = selectors
packet['cases'] = {'total': 7, 'new': 6, 'original_causal': 1, 'native_after': 'ALL_UNRUN'}
packet['hardening_author_preparation'] = {
    'readonly_assistant': '/root/recon_takeover/system_ast_audit',
    'H1_M01_M02_M15_H2_M01': 'whole subjects exact; each actual anchor before/after count1',
    'H5_engine_rows': ['M5-04','NEW-E11-CF-03','NEW-E11-CF-05','NEW-E11-CF-06','NEW-E11-CF-06b','NEW-E11-CF-07','NEW-E11-CF-08','NEW-E11-CF-09','E12R-E01','E12R-E02'],
    'H5_anchor_counts': 'all10 original/current1/1; all literal killing paths/nodes exist',
    'stale_anchor_found': False,
    'meaning': 'AST preparation only; current affected H1-H5 actual execution remains required before merge/full readiness; no move/split of an original method.',
}
scope_paths = ['.cache/p5-design/PLAN.md','.cache/brain-design/PLAN.md','docs/spec/RULES-PRECEDENCE.md','docs/spec/readme-answers.md']
packet['effective_canonical_inputs'] = {p: sha((ROOT/p).read_bytes()) for p in scope_paths}
packet['effective_scope'] = 'EXTERNAL-COMPONENTS + HUMMINGBOT + JESSE + AGENT-ENGINE-REFERENCES + COMPONENT-PHASE-EXIT current; P5 Nautilus comparison stays original OMS owner; all per-phase useful allocated deliverables remain blockers until qualified. PORTAL-REACT-TS and PORTAL-DESIGN-CONTINUITY affect17-20/brain migration, not SYSTEM source contract. Root approved 8d3-source4primitive contract, source leases and original state/authority unchanged; no package install/second OMS/risk/signing/boot grant.'
receipt = ROOT / '.cache/integration/receipts/E11-SYSTEM-BOUNDED-019ac227b.json'
raw = WT / '.cache/linux-gate/E11-SYSTEM-BOUNDED-019ac227b/run-0001/pytest-A.log'
packet['measured_original_before'] = {
    'receipt': str(receipt), 'receipt_sha256': sha(receipt.read_bytes()),
    'raw': str(raw), 'raw_sha256': sha(raw.read_bytes()),
    'result': 'Original official019 legA clean RED1:20k setup+unheld baseline passed, intended Core heldWriter watchdog2s failed. cbeb setupRED retained separately. No after/native remedy result yet.',
}
packet['limits'] = 'SOURCE_WIP/native_afterUNRUN; Root owns one integrated review, default clean pregate/printed all-owner affected leg, actual original causal+meaningful new controls/H1-H5, whole-source/native acceptance, startup consumer/report ABI, merge/release/phase5+6. Source156 frozen Root-owned; no author native/router/default-ready/LIVE.'
(Q/'SOURCE_PROOF.json').write_text(json.dumps(packet,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
(Q/'LITERAL_NATIVE_SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8',newline='\n')

env = dict(os.environ, PYTHONPATH=str(WT/'src'))
checks = [
    [str(ROOT/'.venv/Scripts/ruff.exe'),'check',*FILES],
    [str(ROOT/'.venv/Scripts/ruff.exe'),'format','--check',*FILES],
    [str(ROOT/'.venv/Scripts/mypy.exe'),'--strict',*FILES],
    ['C:/Python314/python.exe','-I','-B','-X','utf8',str(ROOT/'_wf/codex-01a187fc/check_async_fixture_loops.py'),str(WT),FILES[3]],
]
results=[]
for i,command in enumerate(checks):
    result=subprocess.run(command,cwd=WT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
    output=result.stdout
    log=Q/f'final-static-{i+1}.log'
    log.write_bytes(output)
    results.append({'command':command,'exit_code':result.returncode,'log':str(log),'sha256':sha(output)})
    if result.returncode:
        (Q/'STATIC_RESULTS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
        raise SystemExit(result.returncode)
(Q/'STATIC_RESULTS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source_proof_sha256':sha((Q/'SOURCE_PROOF.json').read_bytes()),'cases':packet['cases'],'current_scope':packet['effective_canonical_inputs'],'static_checks_green':len(results)},indent=2))
