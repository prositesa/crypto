"""Freeze only the released eight files and a native proposal; no project imports/tests."""
import ast
import hashlib
import json
import shutil
import tomllib
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
OUT = ROOT / '.cache/continuation-20261024/p6-si6a-protocol-profile'
paths = [
    'src/trader_safebox/attestd/__init__.py', 'src/trader_safebox/attestd/protocol.py',
    'src/trader_safebox/attestd/spawn_profile.py', 'src/trader_safebox/attestd/data/__init__.py',
    'src/trader_safebox/attestd/data/deciders.toml', 'tests/safebox/attestd/__init__.py',
    'tests/safebox/attestd/test_protocol.py', 'tests/safebox/attestd/test_spawn_profile.py',
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    assert not path.exists()
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


static_path = OUT / 'static-final/receipt.json'
static = json.loads(static_path.read_text(encoding='utf-8'))
assert static['status'] == 'STATIC_PASS'
pins = {path: sha(WT / path) for path in paths}
assert pins == static['source_files']
data = tomllib.loads((WT / paths[4]).read_text(encoding='utf-8'))
assert len(data['profiles']) == 4
assert all(row['tree_sha256'] == '' and row['outer_timeout_ms'] == 300000 for row in data['profiles'])
counts = {}
for path in paths:
    source = WT / path
    if path.endswith('.py'):
        tree = ast.parse(source.read_bytes(), filename=path)
        compile(tree, path, 'exec')
        if path.startswith('tests/'):
            for node in tree.body:
                if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
                    continue
                count = 1
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                        values = decorator.args[1]
                        if isinstance(values, (ast.List, ast.Tuple)):
                            count *= len(values.elts)
                        else:
                            assert ast.unparse(values) == 'tuple(wire.CallKind)'
                            count *= 7
                counts[path + '::' + node.name] = count
    frozen = OUT / 'frozen' / path
    frozen.parent.mkdir(parents=True, exist_ok=True)
    assert not frozen.exists()
    shutil.copyfile(source, frozen)
    assert sha(frozen) == pins[path]
selectors = [
    'tests/safebox/attestd/test_protocol.py',
    'tests/safebox/attestd/test_spawn_profile.py',
    'tests/safebox/frozen/test_boundary.py',
    'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src',
    'tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module',
    'tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8',
    'tests/architecture/test_tripwires.py::test_package_docstrings_name_the_owner_phase_that_the_scope_table_uses',
    'tests/architecture/test_tripwires.py::test_the_safe_box_grants_name_a_file_that_exists_and_the_plan',
    'tests/architecture/test_tripwires.py::test_the_safe_box_adds_exactly_its_pinned_restricted_grants',
    'tests/architecture/test_tripwires.py::test_the_safe_box_package_is_new_exists_and_names_the_plan',
]
for selector in selectors:
    parts = selector.split('::')
    tree = ast.parse((WT / parts[0]).read_bytes())
    if len(parts) == 2:
        assert any(isinstance(node, ast.FunctionDef) and node.name == parts[1] for node in tree.body), selector
selection = {
    'status': 'NATIVE_PENDING_ROOT_MANIFEST_CHECKPOINT', 'selectors': selectors,
    'new_case_count_static': sum(counts.values()), 'new_case_counts': counts,
    'expected_existing_boundary_cases_static': sum(isinstance(node, ast.FunctionDef) and node.name.startswith('test_') for node in ast.parse((WT / selectors[2]).read_bytes()).body) + len(selectors) - 3,
    'no_project_imports_or_pytest_execution': True,
    'scope': 'new pure protocol/profile component plus genuinely affected import/MANIFEST/scope controls only',
}
save(OUT / 'native-selection.json', selection)
manifest = WT / 'src/trader_safebox/data/MANIFEST.toml'
save(OUT / 'manifest-rows-for-root.json', {'path': 'src/trader_safebox/data/MANIFEST.toml',
                                        'file_rows': [{'path': path, 'kind': 'FILE', 'sha256': pin} for path, pin in pins.items()],
                                        'existing_manifest_sha256_at_seal': sha(manifest), 'agent_did_not_edit': True})
preserved = ['src/trader_safebox/wire.py', 'src/trader_safebox/data/peers.toml',
             'tests/safebox/frozen/test_boundary.py', 'tests/architecture/rules/scope_sb.py',
             'src/trader_harness/supervisor/runner.py', 'src/trader_harness/supervisor/env.py',
             'src/trader_domain/brain_specs.py', 'src/trader_domain/brain_wire.py']
receipt = {
    'status': 'FROZEN_SOURCE_ONLY_STATIC_GREEN_NATIVE_PENDING',
    'release': {'PR13_claim': '784e76b07d3003f6c1f864cb7a9ec55b18858752',
                'canonical_claim': '3e04b270', 'sync_session': 81927, 'exit': 0, 'up': 1271, 'down': 0, 'conflicts': 0},
    'owned_paths': pins, 'static_receipt_sha256': sha(static_path),
    'data_provenance_sha256': sha(OUT / 'data-provenance.json'),
    'native_selection_sha256': sha(OUT / 'native-selection.json'),
    'root_manifest_rows_sha256': sha(OUT / 'manifest-rows-for-root.json'),
    'preserved_dependency_pins': {path: sha(WT / path) for path in preserved},
    'implementation': ['closed six-field call.run with explicit text-only body and no execution/attestation overrides',
                       'provider binding from externally authenticated peer uid and table metadata only',
                       'immutable strict TOML profiles and exact AMEND6 resource table',
                       'all four real tree pins held; no fabricated digest',
                       'PC2-14 final rendered UTF8 equality bound; Codex output-file spellings refused',
                       'C9 explicit cloud timeout categories and min(role,ceiling,remaining-2s), no clock/role inference'],
    'deliberate_B5_subset_delta': 'Codex -o/{last_file} omitted by AMEND6; existing B5 source unchanged and comparison test names this exact difference.',
    'unimplemented_not_acceptance': ['release signature/tree verification', 'server/socket/CallPort adapter',
                                    'actual exec/SCM_RIGHTS/RSS/slot/timeout enforcement',
                                    'charter byte custody/attestation/authority registration',
                                    'Grok watcher/S09/full B6/SI6A/Phase6'],
    'checks': {'ruff': 'PASS7', 'format': 'PASS7', 'strict_mypy': 'PASS7',
               'TOML_static_parse': 'PASS', 'pytest': 'NOT_RUN', 'native': 'NOT_RUN',
               'incomplete_manifest_checks': 'NOT_RUN'},
}
save(OUT / 'source-ready.json', receipt)
print(json.dumps({'status': receipt['status'], 'receipt': str(OUT / 'source-ready.json'),
                  'sha256': sha(OUT / 'source-ready.json'), 'owned_paths': pins,
                  'new_static_cases': sum(counts.values()), 'selection_sha256': receipt['native_selection_sha256']}))
