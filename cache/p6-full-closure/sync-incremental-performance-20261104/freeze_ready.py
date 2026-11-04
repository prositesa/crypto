from pathlib import Path
import ast
import difflib
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/sync-incremental-performance-20261104'
names = ['scripts/sync_state.py', 'tests/unit/scaffold/test_sync_state.py']
def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
def functions(text: str) -> dict[str, str]:
    found = {}
    def visit(nodes: list[ast.stmt], prefix: str) -> None:
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                visit(node.body, prefix + node.name + '.')
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[prefix + node.name] = ast.dump(node)
    visit(ast.parse(text).body, '')
    return found
proof = {}
patches = []
counts = {}
for name in names:
    before = (out / 'original' / name).read_text(encoding='utf-8')
    after = (out / 'files' / name).read_text(encoding='utf-8')
    old, new = functions(before), functions(after)
    changed = sorted(key for key, value in old.items() if new.get(key) != value)
    added = sorted(set(new) - set(old))
    if name.startswith('scripts/'):
        assert changed == ['_take', 'run_sync', 'sync_state']
        assert added == ['write_selected_blobs']
        old_nodes = [ast.dump(node) for node in ast.parse(before).body if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        new_nodes = [ast.dump(node) for node in ast.parse(after).body if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        assert old_nodes == new_nodes
    else:
        assert changed == [] and len(added) == 3
    proof[name] = {'changed_original_functions': changed, 'added_functions': added, 'unchanged_original_function_count': len(old) - len(changed)}
    diff = list(difflib.unified_diff(before.splitlines(), after.splitlines(), fromfile='a/' + name, tofile='b/' + name, lineterm=''))
    counts[name] = sum(line[:1] in ('+', '-') for line in diff if not line.startswith(('+++', '---')))
    patches.append('\n'.join(diff))
proof.update({'all_original_tests_AST_unchanged': True, 'all_imports_classes_constants_filters_base_format_unchanged': True, 'all_selection_secret_scan_path_case_race_delete_history_lock_functions_AST_unchanged': True, 'no_actual_base_json_content_read': True, 'native_execution': False, 'source_test_diff_add_delete': counts, 'total_source_test_diff': sum(counts.values()), 'plus_four_coordination_lines': sum(counts.values()) + 4})
(out / 'AST-and-size-proof.json').write_bytes((json.dumps(proof, indent=2) + '\n').encode('utf-8'))
(out / 'candidate.patch').write_bytes(('\n'.join(patches) + '\n').encode('utf-8'))
test = (out / 'files' / names[1]).read_text(encoding='utf-8')
new_tests = proof[names[1]]['added_functions']
selectors = [names[1] + '::' + name for name in new_tests]
cases = 0
for node in ast.parse(test).body:
    if isinstance(node, ast.FunctionDef) and node.name in new_tests:
        number = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                assert ast.literal_eval(decorator.args[0]) != 'request'
                number *= len(ast.literal_eval(decorator.args[1]))
        cases += number
(out / 'selectors.json').write_bytes((json.dumps({'selectors': selectors, 'literal_AST_preflight': True, 'reserved_request_absent': True, 'cases': cases}, indent=2) + '\n').encode('utf-8'))
baseline = out / 'baseline-v1/tests/unit/scaffold/test_sync_state.py'
baseline.parent.mkdir(parents=True)
baseline.write_bytes((out / 'files' / names[1]).read_bytes())
baseline_ready = {'state': 'BASELINE_SOURCE_READY_UNRUN', 'test_file': str(baseline), 'test_sha256': sha(baseline), 'production_source_before_sha256': sha(out / 'original' / names[0]), 'selectors': selectors, 'expected_original_failures': {'base_reads': 'load_base called twice, expected once', 'warm_copies': 'oldbody repeated fast-import instead of no import / one unique cold body', 'lookup_error': 'old source never checks existing selected body and imports instead of aborting'}, 'all_original_test_functions_AST_held': True, 'native_run': False}
(out / 'baseline-v1/SOURCE_READY.json').write_bytes((json.dumps(baseline_ready, indent=2) + '\n').encode('utf-8'))
ruff = json.loads((out / 'ruff-first.json').read_text(encoding='utf-8'))
mypy = json.loads((out / 'mypy-first.json').read_text(encoding='utf-8'))
assert all(item['exit'] == 0 for item in ruff) and mypy['exit'] == 0
ready = {'state': 'SOURCE_READY_STATIC_ONLY', 'claim': 'main3bdebfd11 / ROOT01a187fc native_ej_existing / win-naji', 'goal': 'Avoid repeated checkpoint decoding and repeated Git import of identical selected bytes without changing what sync selects or preserves', 'files': {name: {'before_sha256': sha(out / 'original' / name), 'after_sha256': sha(out / 'files' / name)} for name in names}, 'concrete_source_cause': ['run_sync formerly decoded/materialized load_base for ensure_manifest, then sync_state decoded same held-lock checkpoint again; observed base size503116044 from Root, contents not read here', '_take formerly fast-imported each uncached accepted file body, including existing exact Git blobs and identical frozen copies; now batch-read exact objects, import only nonmatching unique byte bodies'], 'safety': ['Every candidate body is still _read_checked, secret-scanned and hashed before selected imports', 'Existing Git bytes must compare exactly; bodies are deduplicated by actual bytes, not just object IDs, so distinct byte variants still go through normal Git import', 'Original batch bytes threshold retained; Git lookup errors fail before new import/checkpoint mutation', 'All filters, racy overwrite rehash, case/path conflicts, mass-deletion refusals, history, atomic checkpoint schema and lock/Router behavior unchanged'], 'source_test_diff': sum(counts.values()), 'with_four_coordination_lines': sum(counts.values()) + 4, 'new_cases': cases, 'proof': {'path': 'AST-and-size-proof.json', 'sha256': sha(out / 'AST-and-size-proof.json')}, 'inputs': {'path': 'readonly-input-pins.json', 'sha256': sha(out / 'readonly-input-pins.json')}, 'selectors': {'path': 'selectors.json', 'sha256': sha(out / 'selectors.json')}, 'baseline': {'path': 'baseline-v1/SOURCE_READY.json', 'sha256': sha(out / 'baseline-v1/SOURCE_READY.json'), 'native': 'UNRUN / ROOT original-source causal proof before fix'}, 'statics': {'ruff_check_format': {'path': 'ruff-first.json', 'sha256': sha(out / 'ruff-first.json'), 'all4_exit0': True}, 'strict_mypy': {'path': 'mypy-first.json', 'sha256': sha(out / 'mypy-first.json'), 'log_sha256': sha(out / 'mypy-first.log'), 'files': 2, 'exit': 0}}, 'patch_sha256': sha(out / 'candidate.patch'), 'remaining': ['No pytest/native/Git operations or live sync/base manipulation by author; Root owns causal runs, full regression, review and verified delivery', 'No measured production wall-clock speedup claim: directory traversal, necessary changed-byte/secret scans, skipped content rescans, base serialization/size and network/object transfer remain real cost', 'Existing read_blobs_batched is reused within the original selected-body byte window; cold new blobs add one local batch lookup, while warm exact bodies avoid compression/import; keep failures explicit', 'Final actual PR metadata/source SIZE and phase gates remain Root-owned; no filters/deletions/lock breaking relaxed']}
(out / 'SOURCE_READY.json').write_bytes((json.dumps(ready, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'ready_sha256': sha(out / 'SOURCE_READY.json'), 'files': ready['files'], 'size': ready['source_test_diff'], 'cases': cases, 'baseline_test': sha(baseline)}))
