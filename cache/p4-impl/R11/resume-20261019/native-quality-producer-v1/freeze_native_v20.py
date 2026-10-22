"""Freeze cache-only sources/tests, exact old mechanisms, and current root metadata."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v20'
ROOT_FREEZE = HERE.parent / 'native-guard-policy-binding-v1/import-runtime-v21/whole2-before.json'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(ROOT_FREEZE) == '629af01ea57081f818a6890e1a5ccbfae7dd3a7f501412e58da4ef9ce82800ed'
freeze = json.loads(ROOT_FREEZE.read_bytes())
meta = runpy.run_path(str(HERE.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='source_metadata_only')
pins, extras = freeze['pins'], freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert len(pins) == 969 and len(extras) == 1
assert all(sha(ROOT / p) == h for p, h in pins.items())
assert all(sha(Path(p)) == h for p, h in freeze['shared_memory_pins'].items())
assert meta['inventory']() == set(pins) | set(extras)
assert all(sha(ROOT / p) == h for p, h in extras.items())
assert meta['git']('rev-parse', 'HEAD') == meta['git']('rev-parse', 'origin/main') == freeze['head']
assert meta['git']('status', '--porcelain') == ''
observed = dict(freeze, status='', authority='Read-only metadata binding only; root HOLD prohibits runtime launch until a fresh released freeze.')
freeze_path = HERE / 'quality-before-root-whole2-v20.json'
assert not freeze_path.exists()
freeze_path.write_bytes((json.dumps(observed, indent=2)+'\n').encode())


def definitions(tree):
    found = {}
    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                found[name] = node
                walk(node.body, name + '.')
    walk(tree.body)
    return found


def dump(node):
    return ast.dump(node, include_attributes=False)


allowed = {
    'src/trader/risk/market_source.py': {'_OwnedMarket', 'OwnedMarketController', 'OwnedMarketController._bind', 'OwnedMarketController._close', 'OwnedMarketController._publish'},
    'src/trader/admin/ctl/market_source.py': {'_scope_valid', 'BinanceMarketSource', 'BinanceMarketSource._source_begin', 'BinanceMarketSource._source_complete'},
    'src/trader/marketdata/publisher.py': {'VerdictPublisher', 'VerdictPublisher.__init__'},
    'src/trader_domain/quality_publication.py': set(),
    'src/trader_domain/market_source.py': set(),
}
baseline_pins = json.loads((HERE / 'baseline-pins.json').read_bytes())['source']
proof, paths, counts = {}, {}, {}
for path in sorted(SOURCE.rglob('*.py')):
    name = path.relative_to(SOURCE).as_posix()
    paths[name] = {'candidate': str(path), 'candidate_sha256': sha(path), 'actual_preimage_sha256': baseline_pins.get(name)}
    new = ast.parse(path.read_bytes())
    if name.startswith('src/'):
        baseline = HERE / 'baseline' / name
        assert sha(ROOT / name) == sha(baseline) == baseline_pins[name] == pins[name]
        old = ast.parse(baseline.read_bytes())
        left, right = definitions(old), definitions(new)
        changed = [n for n in left if dump(left[n]) != dump(right[n])]
        assert set(changed) <= allowed[name], (name, changed)
        special = {}
        if name.endswith('/publisher.py'):
            init = deepcopy(right['VerdictPublisher.__init__'])
            init.body = [n for n in init.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Attribute) and n.target.attr == '_native_quality_candidate')]
            assert dump(init) == dump(left['VerdictPublisher.__init__'])
            special['init_exact_after_one_transient_annotation_removed'] = True
        if name == 'src/trader/risk/market_source.py':
            legacy = deepcopy(right['OwnedMarketController._publish'])
            extras = [n for n in legacy.body if isinstance(n, ast.If) and any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == '_NQ_NATIVE_PUBLISH' for x in ast.walk(n))]
            assert len(extras) == 1
            legacy.body.remove(extras[0])
            constructors = [n for n in ast.walk(legacy) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == '_OwnedMarket']
            assert len(constructors) == 1 and len(constructors[0].args) == 4
            assert dump(constructors[0].args[-1]) == dump(ast.parse('market.native_quality', mode='eval').body)
            constructors[0].args.pop()
            assert dump(legacy) == dump(left['OwnedMarketController._publish'])
            special['legacy_publish_whole_AST_exact_after_native_dispatch_and_child_carry_removed'] = True
        if name == 'src/trader_domain/market_source.py':
            assert dump(left['_SourceOperations']) == dump(right['_SourceOperations'])
            special['WHOLE_original_SourceOperations_class_AST_exact'] = True
        functions = [n for n, node in left.items() if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        proof[name] = {'baseline_sha256': sha(baseline), 'candidate_sha256': sha(path), 'original_function_count': len(functions),
                       'AST_exact_old_functions': [n for n in functions if n not in changed], 'declared_changed_definitions': changed,
                       'original_module_docstring_exact': ast.get_docstring(old, clean=False) == ast.get_docstring(new, clean=False), **special}
        assert proof[name]['original_module_docstring_exact']
    else:
        assert not (ROOT / name).exists()
        cases = {}
        for node in new.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
                continue
            total = 1
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                    assert isinstance(decorator.args[1], (ast.Tuple, ast.List))
                    total *= len(decorator.args[1].elts)
            cases[node.name] = total
        counts[name] = cases

old_tests, old_count = {}, 0
for name in counts:
    old = ast.parse((HERE / 'candidates-v8-unfixed' / name).read_bytes())
    new = ast.parse((SOURCE / name).read_bytes())
    left, right = definitions(old), definitions(new)
    changed = [n for n in left if dump(left[n]) != dump(right[n])]
    assert changed in ([], ['test_cleanup_exception_after_cas_keeps_atomic_winner_and_history']), changed
    if changed:
        old_asserts = [dump(n) for n in ast.walk(left[changed[0]]) if isinstance(n, ast.Assert)]
        new_asserts = [dump(n) for n in ast.walk(right[changed[0]]) if isinstance(n, ast.Assert)]
        assert old_asserts == new_asserts
    old_tests[name] = {'v8_sha256': sha(HERE / 'candidates-v8-unfixed' / name), 'v20_sha256': sha(SOURCE / name),
                       'all_other_old_definitions_AST_exact': True, 'changed_function': changed,
                       'cleanup_all_original_assertions_AST_exact': True,
                       'cleanup_setup_change': 'Fixed off-lock _NQ_DISCARD/_NQ_END phase hooks replace now-refused operation instance method donation; end teardown uses retained original lease end. Actual positive winner/history and after-CAS exception oracles are retained.' if changed else None}
expected = sum(sum(v.values()) for v in counts.values())
assert expected == 76, expected
ast_path = HERE / 'candidate-v20-original-AST-and-oldtests-proof.json'
assert not ast_path.exists()
ast_path.write_bytes((json.dumps({'sources': proof, 'old_v8_tests': old_tests, 'new_static_case_counts': counts,
                                'expected_new_cases': expected, 'old_actual_tests_not_edited': True,
                                'raw_v5_44plus1_and_v8_causal2_RED_not_relabelled': True}, indent=2)+'\n').encode())
bundle = {'status':'FROZEN_CACHE_SOURCE_TEST_INPUTS_STATIC_CLEAR_RUNTIME_HOLD',
          'root_scope_sha256':'5a4bdbf287c63e64591d901d2541ef0621be9df87b381946c5a089725514d2a9',
          'quality_baseline':'2c60f302057233557032ed53651d1e42e0efdd94',
          'current_actual_epoch_metadata_only':freeze['head'], 'root_freeze_sha256':sha(ROOT_FREEZE), 'freeze_sha256':sha(freeze_path),
          'paths':paths, 'ast_proof_sha256':sha(ast_path), 'expected_new_cases':expected,
          'ruff_receipt_sha256':sha(HERE / 'static-v20-final/receipt.json'),
          'mypy_receipt_sha256':sha(HERE / 'mypy-v20-final/receipt.json'),
          'runtime_not_started':True, 'await_root_new_freeze_release':True,
          'native_boundary':'Held original functions, original C field readers/writers, native string-key checks before lookup, initial slot/header/completion/update/source/controller/repository storage anchors, same full-root CAS and native history child. No dynamic operation dispatch under the publication lock.',
          'limits':'Finite native completion metadata only; no arbitrary Python closure/global/interpreter rewrite isolation. No session routing, native UTC-dependent consumer judgment, proof scheduling, ENTRY or quality runtime completion.',
          'historical_evidence':['v3 probe2 PASS belongs only exact v3','v5 matrix45 RED44plus1 remains RED','v8 late causal2 actual functional RED remains RED'],
          'no_actual_source_docs_memory_git_router_writes':True}
target = HERE / 'candidate-bundle-v20-pinned.json'
assert not target.exists()
target.write_bytes((json.dumps(bundle, indent=2)+'\n').encode())
print(json.dumps({'bundle':str(target),'sha256':sha(target),'ast_sha256':sha(ast_path),'expected_cases':expected,
                  'source_pins':{n:r['candidate_sha256'] for n,r in paths.items()}}, indent=2))
