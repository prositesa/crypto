from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1'
BASE = '74d1003f4dd80f5783363e80476016f69304737e'
source = 'src/trader/execution/protection.py'
test = 'tests/unit/service/test_native_recon_algo_receiver.py'
before = ast.parse(subprocess.check_output(['git', 'show', BASE + ':' + source], cwd=W).decode('utf-8'))
after = ast.parse((W / source).read_text(encoding='utf-8'))
def classes(parsed):
    return {node.name: node for node in parsed.body if isinstance(node, ast.ClassDef)}
def functions(parsed):
    return {node.name: node for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
def dump(node):
    return ast.dump(node, include_attributes=False)
old_classes, new_classes = classes(before), classes(after)
for name, node in old_classes.items():
    if name != 'ProtectionDesk':
        assert dump(node) == dump(new_classes[name]), name
old_methods = functions(old_classes['ProtectionDesk'])
new_methods = functions(new_classes['ProtectionDesk'])
for name, node in old_methods.items():
    changed = new_methods[name]
    if name == '__init__':
        changed = ast.parse(ast.unparse(changed)).body[0]
        kept = []
        removed = 0
        for statement in changed.body:
            if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Attribute) and statement.target.attr == '_native_recon_prepared':
                removed += 1
            else:
                kept.append(statement)
        assert removed == 1
        changed.body = kept
    assert dump(node) == dump(changed), name
for name, node in functions(before).items():
    assert dump(node) == dump(functions(after)[name]), name
added = sorted(new_methods.keys() - old_methods.keys())
assert added == ['_abort_native_recon_algo', '_check_native_recon_algo', '_install_native_recon_algo', '_prepare_native_recon_algo']
parsed = ast.parse((W / test).read_text(encoding='utf-8'))
selectors = [node.name for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]
assert len(selectors) == 4
for node in ast.walk(parsed):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        assert 'request' not in [x.strip() for x in ast.literal_eval(node.args[0]).split(',')]
for name in ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader/store/repos/execution.py']:
    assert (W / name).read_bytes() == subprocess.check_output(['git', 'show', BASE + ':' + name], cwd=W)
Q.mkdir(parents=True, exist_ok=True)
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
indices = [i for i, line in enumerate(lines) if line.startswith('SOURCE_WIP / NATIVE_UNRUN. recon_takeover successor')]
assert len(indices) == 1
claim = lines[indices[0]].rstrip()
claim += ' ALGO prepared FOUNDATION checkpoint: additive Desk private prepare/check/abort/install +private immutable same-selected-tuple data record and closed complete image codec; actual task acquires original per-trade lock and retains it, no original reducer replay/cover mutation/effect I/O during stage. Same original task alone can abort; install requires bound actual Source commit validation, no validator means refusal. All original protection algorithms AST EXACT after removing one new init dictionary assignment; no move/refactor/H1 exception. New whole service test6UNRUN exercises ORIGINAL Desk/ExecEngine/SimExchange DATA, actual locks, cancelled observer/foreign task refusal, separate mutable collections, absent native Source validator and foreign/changed staging refusal. These are staging/lock DATA witnesses, NOT actual native Source/Store/FULL/commit acceptance. Ruff/check/format/strictmypy2 GREEN;32 task-origin import contracts GREEN. Initial new-code lint findings corrected before any native; source-only. Pending Source/Store/full receipt/effect recovery/child producer integration remains OPEN and existing full ALGO refusal remains. Evidence algo-prepared-receiver-v1/SOURCE_PROOF.json. Next add owned Source completionTask using original jobs._collect and same FULL pending image/effect metadata; pin new callbacks, implement true receipt installation and durable effect recovery before claiming receiver readiness. '
claim = claim.rstrip()
lines[indices[0]] = claim
indices = [i for i, line in enumerate(lines) if line.startswith('| E13/E17 native reconciliation runtime |')]
assert len(indices) == 1
lines[indices[0]] = '| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | ' + claim + ' |'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for command in [['git', 'diff', '--check'], ['git', 'add', '--', source, test, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'feat(recon): stage original algo data under actual cover task locks']]:
    subprocess.run(command, cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
proof = {'status':'SOURCE_FOUNDATION_ONLY/NATIVE6UNRUN/UNWIRED', 'base':BASE, 'head':head, 'owner':'/root/recon_takeover', 'files':{name:hashlib.sha256((W/name).read_bytes()).hexdigest() for name in [source,test]}, 'added_methods':added, 'original_desk_methods_exact_after_single_new_init_field_inverse':len(old_methods), 'original_global_functions_and_other_classes_exact':True, 'new_selectors':[test+'::'+name for name in selectors], 'nodes_unrun':6, 'data_test_limit':'Original Desk/ExecEngine/SimExchange and actual asyncio lock/task; explicitly memory-only checkpoint DATA is NOT actual native Source, Store, FULL pass, COMMIT or exchange/LIVE authority', 'statics':'ruff/check/format/strictmypy2 exit0;32 task-source import contracts kept/0broken', 'source_store_execution_unchanged_from_base':True, 'native_source_full_algo_refusal':'retained exact, not activated', 'initial_statics':'I001/format, PLR2004 fixed with exact tuple-shape constant; narrow TRY301 cleanup rationale, return out of try, private native owner SLF001 rationale; no native before correction', 'ownership':'Root approved bounded API, PR153 frozen Root release and PR149 UID inherited overlap explicit no-active-writer release before claim74d; no shared infrastructure edit', 'remaining':'Actual Source original sidecar capture/completionTask/Full pending images+effect references/true receipt validation+loop install/effect debt recovery/existing concrete opaque child reader; all Source/phase OPEN', 'no_causal_fix':'QUERY early-history OPEN1 and absence fence unchanged; causal11+6 nativeUNRUN until Root exactclean pre-gate/current-parent remedies and affected-leg release', 'next':'Continue same branch/source tasks; no new worktree/memory, no fullgate/native outside Root release'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'native_unrun':6,'original_desk_methods_exact_inverse':len(old_methods)},indent=2))
