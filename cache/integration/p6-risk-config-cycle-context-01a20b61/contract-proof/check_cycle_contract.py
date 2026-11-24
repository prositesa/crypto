"""Pure AST/Git inverse proof for the released P5 cycle delta; executes no product code."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
AREA = ROOT / '.cache/integration/p6-risk-config-cycle-context-01a20b61'
OUT = AREA / 'contract-proof'
BASE = '8fc49877567ebf9f05362be66a931586be0b91ba'
OLD_ROOT = '4c2399027f0b965601146b8a547e6bbeddbb40fd'
P5_BASE = '66c41697261b75bc448963fbf715cef07573b12e'
P5 = '97a7f7cd9610d1dff7685cb1ce053d5b0fdfd274'
OLD_MODULE = 'trader.config.native_runtime'
NEW_MODULE = 'trader.admin.native_configuration'
PATHS = [
    'src/trader/config/native_runtime.py',
    'src/trader/admin/native_configuration.py',
    'src/trader/admin/ctl/market_source.py',
    'src/trader/risk/paper_config.py',
    'src/trader/risk/paper_prepared.py',
    'src/trader/sys/service/execution_bootstrap.py',
    'src/trader/sys/service/paper_runtime.py',
    'src/trader/sys/service/runtime_config.py',
    'tests/unit/config/test_native_history_architecture.py',
    'tests/unit/service/test_runtime_config.py',
]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(['git', *args], cwd=ROOT, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def source(head: str, path: str) -> bytes:
    return git('show', f'{head}:{path}')


def tree(raw: bytes) -> ast.Module:
    return ast.parse(raw)


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def named(owner: ast.Module | ast.ClassDef, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef:
    matches = [n for n in owner.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and n.name == name]
    assert len(matches) == 1, (name, len(matches))
    return matches[0]


def raw_node(raw: bytes, node: ast.AST) -> bytes:
    assert hasattr(node, 'lineno') and hasattr(node, 'end_lineno')
    begin = min([node.lineno, *(n.lineno for n in getattr(node, 'decorator_list', []))])
    return b''.join(raw.splitlines(keepends=True)[begin - 1:node.end_lineno])


def exact_functions(before: bytes, after: bytes, exceptions: set[str]) -> list[str]:
    old, new = tree(before), tree(after)
    held = []
    for node in old.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and node.name not in exceptions:
            counterpart = named(new, node.name)
            assert raw_node(before, node) == raw_node(after, counterpart), node.name
            held.append(node.name)
    return held


def remove_import(owner: ast.AST, module: str, expected_name: str) -> int:
    removed = 0
    for node in ast.walk(owner):
        for _field, value in ast.iter_fields(node):
            if not isinstance(value, list):
                continue
            for item in value[:]:
                if isinstance(item, ast.ImportFrom) and item.module == module:
                    assert [(n.name, n.asname) for n in item.names] == [(expected_name, None)]
                    value.remove(item)
                    removed += 1
    return removed


def stripped_imports(raw: bytes, module: str) -> tuple[ast.Module, list[dict[str, object]]]:
    value = tree(raw)
    sites: list[dict[str, object]] = []

    def visit(node: ast.AST, scope: tuple[str, ...]) -> None:
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            scope += (node.name,)
        elif isinstance(node, ast.If):
            scope += ('if:' + ast.unparse(node.test),)
        for _field, children in ast.iter_fields(node):
            if isinstance(children, list):
                for item in children[:]:
                    if isinstance(item, ast.ImportFrom) and item.module == module:
                        sites.append({'scope': list(scope), 'names': [(n.name, n.asname) for n in item.names]})
                        children.remove(item)
                    elif isinstance(item, ast.AST):
                        visit(item, scope)
            elif isinstance(children, ast.AST):
                visit(children, scope)

    visit(value, ())
    return value, sorted(sites, key=lambda row: json.dumps(row, sort_keys=True))


def check(candidate: Path) -> dict[str, object]:
    candidate = candidate.resolve()
    assert candidate.is_relative_to(AREA.resolve()), candidate
    records: dict[str, object] = {}
    before_hashes = {}
    for path in PATHS:
        if path != 'src/trader/admin/native_configuration.py':
            before_hashes[path] = {'root8fc': sha(source(BASE, path)), 'p5_pre_cycle66': sha(source(P5_BASE, path))}

    # The complete 107-line owner module moves, with every method and refusal byte held.
    old_path, new_path = PATHS[:2]
    old = source(BASE, old_path)
    moved = (candidate / new_path).read_bytes()
    assert not (candidate / old_path).exists()
    assert old == moved == source(P5, new_path)
    assert sha(moved) == 'a2f4f59cbe689b71bbfc604b26bd7213581b4f8584927540ccd5b03c17bca276'
    assert len(moved.splitlines()) == 107
    records['moved_owner'] = {'whole_module_107_lines_byte_exact': True, 'sha256': sha(moved), 'old_blob': git('rev-parse', f'{BASE}:{old_path}').decode().strip(), 'no_compatibility_reexport': True}

    # The six actual importer sites change only the module, in their same lexical scope.
    importer_paths = [PATHS[2], PATHS[5], PATHS[7], PATHS[9]]
    imports = []
    for path in importer_paths:
        before = source(BASE, path)
        after = (candidate / path).read_bytes()
        old_tree, old_sites = stripped_imports(before, OLD_MODULE)
        new_tree, new_sites = stripped_imports(after, NEW_MODULE)
        assert dump(old_tree) == dump(new_tree), path
        assert old_sites == new_sites and old_sites, path
        assert not any(isinstance(n, ast.ImportFrom) and n.module == OLD_MODULE for n in ast.walk(tree(after)))
        imports.extend({'path': path, **row} for row in old_sites)
    assert len(imports) == 6
    records['six_importer_only_sites'] = imports

    # Risk's readonly historical port is the reviewed actual P5 declaration, with no other body copy.
    path = PATHS[3]
    before, after = source(BASE, path), (candidate / path).read_bytes()
    expected = tree(before)
    assert remove_import(expected, 'trader.config.settings', 'Settings') == 1
    native = named(expected, '_NativeConfigurationSource')
    assert isinstance(native, ast.ClassDef)
    historical = named(native, 'historical_settings')
    assert isinstance(historical, ast.FunctionDef)
    assert ast.unparse(historical.returns) == 'Settings'
    historical.returns = ast.Name(id='_HistoricalSettings', ctx=ast.Load())
    port = copy.deepcopy(named(tree(source(P5, path)), '_HistoricalSettings'))
    assert isinstance(port, ast.ClassDef)
    expected.body.insert(expected.body.index(native), port)
    assert dump(expected) == dump(tree(after)), path
    root_class = named(tree(before), 'NativePaperConfigurationOwner')
    new_class = named(tree(after), 'NativePaperConfigurationOwner')
    assert isinstance(root_class, ast.ClassDef) and isinstance(new_class, ast.ClassDef)
    old_match, new_match = named(root_class, '_match_record'), named(new_class, '_match_record')
    assert raw_node(before, old_match) == raw_node(after, new_match)
    assert source(OLD_ROOT, path) == before
    assert 'native_paper_configuration_from_bytes(record.raw)' in ast.unparse(old_match)
    assert 'native_paper_configuration_bytes(record.activation) != record.raw' in ast.unparse(old_match)
    assert not any(isinstance(n, ast.Name) and n.id in {'Any', 'cast'} for n in ast.walk(port))
    records['risk_historical_port'] = {'whole_root_AST_inverse_exact': True, 'new_port_exact_reviewed_P5_AST': True, 'root_match_record_bytes_held': True, 'root4c_equals_root8fc_entire_file': True, 'divergence_is_inherited_not_recent20_repairs': True, 'no_new_Any_or_cast': True, 'opaque_getter_argument_limit_disclosed': 'Callable[...,object] does not prove arbitrary argument ABI; actual same selected registry Key is retained by composition.', 'all_other_definitions_byte_held': exact_functions(before, after, {'_NativeConfigurationSource'})}

    # Preparation loses only the Config imports/global metadata getter; actual custody checks remain.
    path = PATHS[4]
    before, after = source(BASE, path), (candidate / path).read_bytes()
    expected = tree(before)
    for module, name in [('functools', 'cache'), ('trader.config.keys', 'PHASE_5_JOURNAL_KEYS'), ('trader.config.registry', 'Key')]:
        assert remove_import(expected, module, name) == 1
    metadata = named(expected, '_RuntimeMetadata')
    assert isinstance(metadata, ast.ClassDef)
    key = next(n for n in metadata.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'key')
    assert ast.unparse(key.annotation) == 'Key[Any]'
    key.annotation = ast.Name(id='object', ctx=ast.Load())
    removed_names = {'_runtime_metadata', '_declare_native_paper_preparation_runtime'}
    assert {n.name for n in expected.body if isinstance(n, ast.FunctionDef) and n.name in removed_names} == removed_names
    expected.body = [n for n in expected.body if not (isinstance(n, ast.FunctionDef) and n.name in removed_names)]
    capture = named(expected, '_runtime_capture')
    new_capture = named(tree(source(P5, path)), '_runtime_capture')
    assert isinstance(capture, ast.FunctionDef) and isinstance(new_capture, ast.FunctionDef)
    old_assignment = next(n for n in capture.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'metadata' for t in n.targets))
    new_assignment = next(n for n in new_capture.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'metadata')
    assert ast.unparse(old_assignment.value) == '_runtime_metadata()'
    assert ast.unparse(new_assignment.value) == 'runtime._preparation_metadata'
    capture.body[capture.body.index(old_assignment)] = copy.deepcopy(new_assignment)
    assert dump(expected) == dump(tree(after)), path
    records['prepared_metadata'] = {'whole_root_AST_inverse_exact': True, 'only_removed_functions': sorted(removed_names), 'runtime_owned_actual_metadata_read': True, 'other_definitions_byte_held': exact_functions(before, after, removed_names | {'_RuntimeMetadata', '_runtime_capture'})}

    # Constructor adds exactly the metadata declaration around the already-validated original Key.
    path = PATHS[6]
    before, after = source(BASE, path), (candidate / path).read_bytes()
    expected = tree(before)
    runtime = named(expected, 'NativePaperRuntime')
    assert isinstance(runtime, ast.ClassDef)
    ctor = named(runtime, '__init__')
    assert isinstance(ctor, ast.FunctionDef)
    p5_runtime = named(tree(source(P5, path)), 'NativePaperRuntime')
    assert isinstance(p5_runtime, ast.ClassDef)
    p5_ctor = named(p5_runtime, '__init__')
    assert isinstance(p5_ctor, ast.FunctionDef)
    inserted = [n for n in p5_ctor.body if isinstance(n, ast.ImportFrom) and n.module == 'trader.risk.paper_prepared']
    inserted += [n for n in p5_ctor.body if isinstance(n, ast.Assign) and any(ast.unparse(t) == 'self._preparation_metadata' for t in n.targets)]
    assert len(inserted) == 2
    assert ast.unparse(inserted[1]) == 'self._preparation_metadata = _RuntimeMetadata(reads[0])'
    anchor = next(n for n in ctor.body if isinstance(n, ast.Assign) and any(ast.unparse(t) == 'self._settings' for t in n.targets))
    ctor.body[ctor.body.index(anchor):ctor.body.index(anchor)] = copy.deepcopy(inserted)
    assert dump(expected) == dump(tree(after)), path
    actual_runtime = named(tree(after), 'NativePaperRuntime')
    assert isinstance(actual_runtime, ast.ClassDef)
    held_methods = []
    for old_method in runtime.body:
        if isinstance(old_method, ast.FunctionDef | ast.AsyncFunctionDef) and old_method.name != '__init__':
            actual_method = named(actual_runtime, old_method.name)
            assert raw_node(before, old_method) == raw_node(after, actual_method), old_method.name
            held_methods.append(old_method.name)
    ctor_text = ast.unparse(named(named(tree(before), 'NativePaperRuntime'), '__init__'))
    required = ['PHASE_5_JOURNAL_KEYS', 'key.name == \'exec.journal.db_timeout_ms\'', 'len(reads) != 1', 'settings.get(reads[0])', 'settings.get(EXEC_REPORT_WAIT_MS)', 'read_wait <= 0', 'report_wait <= 0']
    assert all(fragment in ctor_text for fragment in required)
    records['runtime_selected_key'] = {'whole_root_AST_inverse_exact': True, 'only_added_constructor_nodes': [ast.unparse(n) for n in inserted], 'original_selected_Key_Settings_get_and_positive_wait_AST_held': required, 'all_other_methods_byte_held': held_methods}

    # Only the retained test reader's file path changes; all assertion and negative bodies are retained.
    path = PATHS[8]
    before, after = source(BASE, path), (candidate / path).read_bytes()
    expected = tree(before)
    fn = named(expected, '_original')
    replacement = copy.deepcopy(named(tree(source(P5, path)), '_original'))
    expected.body[expected.body.index(fn)] = replacement
    assert dump(expected) == dump(tree(after)), path
    literal_asserts = {}
    for path in [PATHS[8], PATHS[9]]:
        old_asserts = [dump(n) for n in ast.walk(tree(source(BASE, path))) if isinstance(n, ast.Assert)]
        new_asserts = [dump(n) for n in ast.walk(tree((candidate / path).read_bytes())) if isinstance(n, ast.Assert)]
        assert old_asserts == new_asserts
        literal_asserts[path] = len(old_asserts)
    assert sum(literal_asserts.values()) == 12
    records['tests'] = {'reader_change_only': True, 'literal_assertion_AST_nodes_held': literal_asserts, 'count_is_12_literal_assertions_not_23_expanded_cases': True}

    evidence = candidate.parent / 'p5-release-evidence/independent-combined-review-7e.json'
    assert sha(evidence.read_bytes()) == '607f7db54b98dbd5370d199fd8ecac6a8c81fb09200ad18d0881086f37c058ef'
    release_review = json.loads(evidence.read_bytes())
    assert release_review['head'] == '7e2838cc6e33be51d3b06f397e8c8be823f7d04d'
    assert release_review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
    return {'status': 'PURE_AST_GIT_RELEASED_CONTRACT_INVERSES_GREEN_RUNTIME_UNRUN', 'root_base': BASE, 'old_root': OLD_ROOT, 'actual_P5_release_source': P5, 'P5_pre_cycle': P5_BASE, 'candidate_tree': str(candidate), 'exact_ten_paths': PATHS, 'before_context_hashes': before_hashes, 'proofs': records, 'P5_combined_review_sha256': sha(evidence.read_bytes()), 'not_an_independent_review_or_phase_acceptance': True, 'product_code_imported_or_executed': False, 'tracked_files_written': False, 'runtime_tests_Docker_native_SSH': False}


if __name__ == '__main__':
    assert len(sys.argv) == 2, 'Usage: check_cycle_contract.py CANDIDATE_TREE'
    OUT.mkdir(parents=True, exist_ok=True)
    result = check(Path(sys.argv[1]))
    output = OUT / 'contract-proof.json'
    output.write_bytes((json.dumps(result, indent=2, sort_keys=True) + '\n').encode())
    print(json.dumps({'status': result['status'], 'proof': str(output), 'sha256': sha(output.read_bytes()), 'candidate_tree': result['candidate_tree']}))
