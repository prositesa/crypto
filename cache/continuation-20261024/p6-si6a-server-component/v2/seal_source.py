"""Freeze the root-requested bounded-close delta; no project imports or test execution."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
BASE = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
original = json.loads((BASE / 'source-ready.json').read_text())
assert hashlib.sha256((BASE / 'source-ready.json').read_bytes()).hexdigest() == '6c4be4399bfad070ce115982fc8c1d02a2340db521a19887846aaef809f45dcd'
files = list(original['owned_paths'])
changed = {'src/trader_safebox/attestd/server.py', 'tests/safebox/attestd/test_server.py'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parsed(path):
    return ast.parse(path.read_text(encoding='utf-8'))


def dump(node):
    return ast.dump(node, include_attributes=False)


def functions(tree):
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for method in node.body:
                if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[node.name + '.' + method.name] = method
    return result


for path, digest in original['preserved_dependency_pins'].items():
    assert sha(WT / path) == digest, path
for path, digest in original['owned_paths'].items():
    assert sha(BASE / 'frozen' / path) == digest
    if path not in changed:
        assert sha(WT / path) == digest
static_path = BASE / 'v2-static-r1/receipt.json'
static = json.loads(static_path.read_text())
assert static['status'] == 'STATIC_PASS'
pins = {path: sha(WT / path) for path in files}
assert pins == static['source_files']
path = 'src/trader_safebox/attestd/server.py'
before = parsed(OUT / 'preimage' / path)
after = parsed(WT / path)
old_defs, new_defs = functions(before), functions(after)
assert set(new_defs) - set(old_defs) == {'AttestServer._close_writer'}
unchanged_functions = sorted(name for name in old_defs if name != 'AttestServer.handle_connection')
assert all(dump(old_defs[name]) == dump(new_defs[name]) for name in unchanged_functions)
reversed_tree = copy.deepcopy(after)
server_class = next(n for n in reversed_tree.body if isinstance(n, ast.ClassDef) and n.name == 'AttestServer')
server_class.body = [n for n in server_class.body if getattr(n, 'name', None) != '_close_writer']
new_handle = next(n for n in server_class.body if getattr(n, 'name', None) == 'handle_connection')
old_handle = old_defs['AttestServer.handle_connection']
next(n for n in new_handle.body if isinstance(n, ast.Try)).finalbody = copy.deepcopy(
    next(n for n in old_handle.body if isinstance(n, ast.Try)).finalbody)
for index, node in enumerate(before.body):
    if isinstance(node, ast.ImportFrom) and node.module == 'contextlib':
        reversed_tree.body.insert(index, copy.deepcopy(node))
assert dump(reversed_tree) == dump(before)
old_tests = functions(parsed(OUT / 'preimage/tests/safebox/attestd/test_server.py'))
new_tests = functions(parsed(WT / 'tests/safebox/attestd/test_server.py'))
assert all(dump(node) == dump(new_tests[name]) for name, node in old_tests.items())
new_cases = sorted(name for name in set(new_tests) - set(old_tests) if name.startswith('test_'))
assert len(new_cases) == 3
selection = json.loads((BASE / 'native-selection.json').read_text())
selection['expected_new_cases_static'] += 3
for name in new_cases:
    selection['case_counts']['tests/safebox/attestd/test_server.py::' + name] = 1
selection['source_pins'] = pins
selection['bounded_close_delta'] = 'Whole-frame configured timeout also bounds close/flush; timeout/error/cancellation aborts. Unconfigured refusal aborts without waiting.'
(OUT / 'native-selection.json').write_text(json.dumps(selection, indent=2, sort_keys=True) + '\n', encoding='utf-8')
rows = [{'path': path, 'sha256': digest} for path, digest in pins.items()]
(OUT / 'manifest-rows-for-root.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')
for path in files:
    target = OUT / 'frozen' / path
    target.parent.mkdir(parents=True, exist_ok=True)
    assert not target.exists()
    target.write_bytes((WT / path).read_bytes())
patch = ''.join(''.join(difflib.unified_diff(
    (OUT / 'preimage' / path).read_text().splitlines(keepends=True),
    (WT / path).read_text().splitlines(keepends=True), fromfile='a/' + path, tofile='b/' + path))
    for path in sorted(changed))
(OUT / 'bounded-close.patch').write_text(patch, encoding='utf-8')
receipt = {
    'status': 'FROZEN_V2_BOUNDED_CLOSE_STATIC_PASS_NATIVE_PENDING',
    'original_freeze': {'path': str(BASE / 'source-ready.json'), 'sha256': sha(BASE / 'source-ready.json')},
    'owned4_pins': pins, 'changed_only2': sorted(changed),
    'other2_slots_paths_byte_exact': {p: digest for p, digest in pins.items() if p not in changed},
    'production_AST_boundary': {'all_old_functions_except_handle_exact': unchanged_functions,
                                'handle_only_finally_changed': True,
                                'whole_module_exact_after_reversing_new_close_method_finally_and_unused_import': True},
    'all_original50_test_function_ASTs_exact': True, 'new_case_names': new_cases,
    'static': {'path': str(static_path), 'sha256': sha(static_path)},
    'native_selection': {'path': str(OUT / 'native-selection.json'), 'sha256': sha(OUT / 'native-selection.json'), 'expected_new_cases_static': 53},
    'close_contract': 'Use only explicitly configured trusted frame_timeout_ms; timeout/OSError or caller cancellation forces transport.abort. None aborts immediately; no numeric product default.',
    'new_oracle': 'Controlled pending writer/drain and never-completing wait_closed must finish before a generous test guard, abort buffer and return pool to0; test guard expiry yields an actual assertion, not donated setup/timeout credit.',
    'native_truth': 'Actual kernel uid1000 negative and actual partial-client checks unchanged; all positive backends/writers remain explicit synthetic component fixtures.',
    'preserved_dependency_pins': original['preserved_dependency_pins'],
    'pytest_runs': 0, 'native_runs': 0, 'Git_or_docs_edits': 0,
}
destination = OUT / 'source-ready.json'
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'path': str(destination), 'sha256': sha(destination),
                  'pins': pins, 'native_selection_sha256': sha(OUT / 'native-selection.json')}, indent=2))
