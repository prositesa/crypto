"""Pin final cache inputs and the current root-owned actual freeze; no product import."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v6'
ADOPTION = HERE.parent / 'native-guard-policy-binding-v1/import-runtime-v21/actual3-adoption.json'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(ADOPTION) == '812022b684194b05111c6f05a526a941c44a6b71ecfbf3ed91a266425a36f347'
adopt = json.loads(ADOPTION.read_bytes())
meta = runpy.run_path(str(HERE.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')
pins = adopt['actual_expected969_pins']
assert len(pins) == 969 and all(sha(ROOT / p) == h for p, h in pins.items())
assert all(sha(Path(p)) == h for p, h in adopt['shared_memory_pins'].items())
extras = adopt['ignored_extra_file_pins_hash_only_no_config_content']
assert meta['inventory']() == set(pins) | set(extras)
assert all(sha(ROOT / p) == h for p, h in extras.items())
assert meta['git']('rev-parse', 'HEAD') == meta['git']('rev-parse', 'origin/main') == adopt['published_claim_head']
assert meta['git']('status', '--porcelain') == adopt['status']
freeze = dict(adopt)
freeze['pins'] = freeze.pop('actual_expected969_pins')
freeze['head'] = freeze.pop('published_claim_head')
freeze['authority'] = 'Root read-only snapshot permission on exact guard3 adoption; no actual quality source edits.'
freeze['adoption_sha256'] = sha(ADOPTION)
freeze_path = HERE / 'quality-before-root-guard21-v6.json'
assert not freeze_path.exists()
freeze_path.write_bytes((json.dumps(freeze, indent=2) + '\n').encode())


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
proof = {}
paths = {}
counts = {}
baseline_pins = json.loads((HERE / 'baseline-pins.json').read_bytes())['source']
for path in sorted(SOURCE.rglob('*.py')):
    name = path.relative_to(SOURCE).as_posix()
    paths[name] = {'candidate': str(path), 'candidate_sha256': sha(path), 'actual_preimage_sha256': baseline_pins.get(name)}
    actual = ROOT / name
    if name.startswith('src/'):
        assert sha(actual) == baseline_pins[name] == pins[name]
        baseline = HERE / 'baseline' / name
        old, new = ast.parse(baseline.read_bytes()), ast.parse(path.read_bytes())
        left, right = definitions(old), definitions(new)
        changed = [name for name in left if dump(left[name]) != dump(right[name])]
        assert set(changed) <= allowed[name], (name, changed)
        # The sole publisher init insertion is the transient candidate annotation.
        if name.endswith('/publisher.py'):
            init = deepcopy(right['VerdictPublisher.__init__'])
            init.body = [n for n in init.body if not (isinstance(n, ast.AnnAssign)
                         and isinstance(n.target, ast.Attribute) and n.target.attr == '_native_quality_candidate')]
            assert dump(init) == dump(left['VerdictPublisher.__init__'])
        functions = [n for n, node in left.items() if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        exact = [n for n in functions if n not in changed]
        proof[name] = {'baseline_sha256': sha(baseline), 'candidate_sha256': sha(path),
                       'original_function_count': len(functions), 'AST_exact_old_functions': exact,
                       'declared_changed_definitions': changed,
                       'original_module_docstring_exact': ast.get_docstring(old, clean=False) == ast.get_docstring(new, clean=False)}
        assert proof[name]['original_module_docstring_exact']
    else:
        assert not actual.exists()
        cases = {}
        for node in ast.parse(path.read_bytes()).body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
                continue
            total = 1
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                    assert isinstance(decorator.args[1], (ast.Tuple, ast.List))
                    total *= len(decorator.args[1].elts)
            cases[node.name] = total
        counts[name] = cases
ast_path = HERE / 'candidate-v6-original-AST-proof.json'
assert not ast_path.exists()
ast_path.write_bytes((json.dumps({'sources': proof, 'new_static_case_counts': counts,
                                'expected_new_cases': sum(sum(v.values()) for v in counts.values()),
                                'actual_old_tests_not_edited': True}, indent=2) + '\n').encode())
bundle = {'status': 'FROZEN_CACHE_SOURCE_TEST_INPUTS_STATIC_CLEAR_RUNTIME_PENDING',
          'root_scope_sha256': '5a4bdbf287c63e64591d901d2541ef0621be9df87b381946c5a089725514d2a9',
          'quality_baseline': '2c60f302057233557032ed53651d1e42e0efdd94',
          'current_actual_guard_epoch_only': freeze['head'], 'freeze_sha256': sha(freeze_path),
          'paths': paths, 'ast_proof_sha256': sha(ast_path),
          'ruff_receipt_sha256': sha(HERE / 'static-v6-final/receipt.json'),
          'mypy_receipt_sha256': sha(HERE / 'mypy-v6-final/receipt.json'),
          'expected_new_cases': sum(sum(v.values()) for v in counts.values()),
          'probe2_runtime_belongs_to_v3_only': True, 'v5_matrix45_remains_RED44_and_1': True,
          'notes': ['No actual source/docs/memory/router/Git edits.',
                    'The sole restored old docstring was corrupted by Windows default decoding in earlier cache builders. v5 restores exact baseline literal bytes/AST.',
                    'Pure scratch reuses legacy math helpers; only the actual bridge/publisher/operations publish.',
                    'No session route, model/ENTRY authority, native runtime completion, or arbitrary private Python graph/closure rewrite isolation.']}
bundle_path = HERE / 'candidate-bundle-v6-pinned.json'
assert not bundle_path.exists()
bundle_path.write_bytes((json.dumps(bundle, indent=2) + '\n').encode())
print(json.dumps({'bundle_sha256': sha(bundle_path), 'freeze_sha256': sha(freeze_path),
                  'ast_sha256': sha(ast_path), 'expected_new_cases': bundle['expected_new_cases'],
                  'changed_old_defs': {p: r['declared_changed_definitions'] for p,r in proof.items()}}, indent=2))
