from pathlib import Path
import ast
import difflib
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/p5-venue-refusal-classification-20261104'
sources = ['src/trader/adapters/bybit/outcomes.py', 'src/trader/adapters/okx/outcomes.py']
tests = ['tests/unit/adapters/bybit/test_write_refusal_catalogue.py', 'tests/unit/adapters/okx/test_write_refusal_catalogue.py']
def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
def funcs(text: str) -> list[str]:
    return [ast.dump(node) for node in ast.parse(text).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))]
def groups(text: str) -> dict[str, set[int]]:
    nodes = {node.target.id: node.value for node in ast.parse(text).body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)}
    def value(node: ast.expr) -> set[int]:
        if isinstance(node, ast.Set):
            return {ast.literal_eval(item) for item in node.elts}
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return value(node.left) | value(node.right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in {'frozenset', 'set'}:
                return value(node.args[0])
            if node.func.id == 'range':
                return set(range(*(ast.literal_eval(arg) for arg in node.args)))
        raise AssertionError(ast.dump(node))
    return {name: value(nodes[name]) for name in ('WRITE_REJECTED_CODES', 'WRITE_HALT_CODES', 'WRITE_CONFLICT_CODES')}
expected = {
    sources[0]: {'WRITE_REJECTED_CODES': {110009, 110092, 110093}, 'WRITE_HALT_CODES': set(), 'WRITE_CONFLICT_CODES': set()},
    sources[1]: {'WRITE_REJECTED_CODES': {50036, 50037, 51112, 51134}, 'WRITE_HALT_CODES': {50120}, 'WRITE_CONFLICT_CODES': {51065}},
}
counts = {}
proof = {}
patches = []
for name in sources:
    before = (out / 'original' / name).read_text(encoding='utf-8')
    after = (out / 'files' / name).read_text(encoding='utf-8')
    assert funcs(before) == funcs(after), name
    old_groups, new_groups = groups(before), groups(after)
    for group, additions in expected[name].items():
        assert old_groups[group] <= new_groups[group]
        assert new_groups[group] - old_groups[group] == additions
    assert sum(len(group) for group in new_groups.values()) == len(set().union(*new_groups.values()))
    proof[name] = {'all_original_function_class_AST_exact': True, 'catalogue_additions_only': {key: sorted(values) for key, values in expected[name].items()}, 'old_members_removed': [], 'groups_disjoint': True}
    lines = list(difflib.unified_diff(before.splitlines(), after.splitlines(), fromfile='a/' + name, tofile='b/' + name, lineterm=''))
    counts[name] = sum(line[:1] in ('+', '-') for line in lines if not line.startswith(('+++', '---')))
    patches.append('\n'.join(lines))
selectors = []
cases = 0
positive_selectors = []
for name in tests:
    after = (out / 'files' / name).read_text(encoding='utf-8')
    assert not (root / name).exists()
    counts[name] = len(after.splitlines())
    patches.append('\n'.join(difflib.unified_diff([], after.splitlines(), fromfile='/dev/null', tofile='b/' + name, lineterm='')))
    for node in ast.parse(after).body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
            continue
        selector = name + '::' + node.name
        selectors.append(selector)
        number = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                parameter_names = ast.literal_eval(decorator.args[0])
                assert 'request' not in ([parameter_names] if isinstance(parameter_names, str) else parameter_names)
                assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                number *= len(decorator.args[1].elts)
        cases += number
        if node.name.startswith(('test_documented_', 'test_missing_function_', 'test_duplicate_algo_')):
            positive_selectors.append(selector)
inputs = json.loads((out / 'readonly-input-pins.json').read_text(encoding='utf-8'))
assert all(sha(root / name) == expected_sha for name, expected_sha in inputs['files'].items())
assert all(sha(root / name) == expected_sha for name, expected_sha in inputs['plans'].items())
(out / 'source-and-scope-proof.json').write_bytes((json.dumps({'sources': proof, 'source_test_add_delete': counts, 'total': sum(counts.values()), 'plus_four_coordination': sum(counts.values()) + 4, 'all_readonly_inputs_and_plans_held': True, 'no_original_tests_or_fakes_edited': True, 'all_old_HTTP_parse_retry_latch_functions_AST_exact': True}, indent=2) + '\n').encode('utf-8'))
(out / 'candidate.patch').write_bytes(('\n'.join(patches) + '\n').encode('utf-8'))
(out / 'selectors.json').write_bytes((json.dumps({'selectors': selectors, 'cases': cases, 'literal_AST_preflight': True, 'reserved_request_absent': True}, indent=2) + '\n').encode('utf-8'))
baseline = out / 'baseline-v1'
for name in tests:
    path = baseline / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((out / 'files' / name).read_bytes())
baseline_ready = {'state': 'BASELINE_TESTS_READY_UNRUN', 'production_before': {name: sha(out / 'original' / name) for name in sources}, 'tests': {name: sha(baseline / name) for name in tests}, 'selectors': positive_selectors, 'expected_original_qualitative_failure': 'New documented catalogue codes return INDETERMINATE instead of expected REJECTED/AUTH_OR_CLOCK/STATE_CONFLICT; no guard/parser fault is used as evidence', 'native_run': False, 'root_must_run_old_source_before_repair': True}
(baseline / 'SOURCE_READY.json').write_bytes((json.dumps(baseline_ready, indent=2) + '\n').encode('utf-8'))
ruff = json.loads((out / 'ruff-first.json').read_text(encoding='utf-8'))
mypy = json.loads((out / 'mypy-first.json').read_text(encoding='utf-8'))
assert all(item['exit'] == 0 for item in ruff) and mypy['exit'] == 0
ready = {'state': 'SOURCE_READY_STATIC_ONLY', 'claim': 'main e95332cd9 / ROOT01a187fc / native_ej_existing / win-naji', 'files': {name: {'before_sha256': sha(out / 'original' / name) if name in sources else None, 'after_sha256': sha(out / 'files' / name)} for name in (*sources, *tests)}, 'scope': 'MV17/MV18 existing Bybit_LINEAR/OKX_SWAP write classifier catalogues only, current MV/FV amendments pinned; no FV grants/product activation, exchange/network sends or retry policy change', 'new_code_semantics': expected and {venue: {group: sorted(values) for group, values in additions.items()} for venue, additions in expected.items()}, 'critical_51065': 'STATE_CONFLICT; existing algo identifier may denote an earlier accepted order. Keep reconciliation/query-by-id uncertainty; no REJECTED/nonexecution or automatic resend claim.', 'expiry': '50036/50037 use existing REJECTED class on valid response; no clock-resync/HALT or automatic retry added. Official transaction-timeout behavior is recorded as supporting inference.', 'source_test_diff': sum(counts.values()), 'with_four_coordination_lines': sum(counts.values()) + 4, 'new_cases': cases, 'proof': {'path': 'source-and-scope-proof.json', 'sha256': sha(out / 'source-and-scope-proof.json')}, 'official_docs': {'path': 'OFFICIAL-DOC-SEMANTICS.json', 'sha256': sha(out / 'OFFICIAL-DOC-SEMANTICS.json'), 'primary_only': True}, 'inputs': {'path': 'readonly-input-pins.json', 'sha256': sha(out / 'readonly-input-pins.json')}, 'selectors': {'path': 'selectors.json', 'sha256': sha(out / 'selectors.json')}, 'baseline': {'path': 'baseline-v1/SOURCE_READY.json', 'sha256': sha(baseline / 'SOURCE_READY.json'), 'native': 'UNRUN / ROOT old-source causal regression first'}, 'statics': {'ruff_check_format': {'path': 'ruff-first.json', 'sha256': sha(out / 'ruff-first.json'), 'all8_exit0': True}, 'strict_mypy': {'path': 'mypy-first.json', 'sha256': sha(out / 'mypy-first.json'), 'log_sha256': sha(out / 'mypy-first.log'), 'files': 4, 'exit': 0}}, 'patch_sha256': sha(out / 'candidate.patch'), 'concrete_old_input_qualification': ['Bybit test_the_write_outcome_table collects new numeric rows; test_the_table_groups_are_disjoint_and_name_the_plan_codes consumes expanded set', 'OKX test_the_item_s_code_decides_a_failed_single_order collects new numeric rows; test_an_auth_or_clock_code_halts_every_later_write gets50120; test_the_okx_groups_are_disjoint consumes expanded groups', 'No read table/classifier, HTTP-status precedence, parser or retry/latch function changed; new tests cover unknown/malformed/mixed/duplicate JSON and5xx/rate overrides'], 'remaining': ['No pytest/native/gate or venue API call performed; Root owns original failures then new/relevant old native cases, current-source review/gates/verified merge', 'Original Claude tests/venuefakes/recon/trailing/tdMode never edited', 'New permission refusal only uses existing HALT; server error text never changes reduce-only flags or enables products', 'Final actual PR metadata SIZE and full phase/router/release gates remain required; a catalogue pass is not phase closure']}
(out / 'SOURCE_READY.json').write_bytes((json.dumps(ready, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'ready_sha256': sha(out / 'SOURCE_READY.json'), 'size': sum(counts.values()), 'with4coord': sum(counts.values()) + 4, 'cases': cases, 'source_proof': proof, 'files': ready['files']}))
