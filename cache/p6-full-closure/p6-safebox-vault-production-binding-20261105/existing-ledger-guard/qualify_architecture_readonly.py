"""Exact committed-input and selector preflight only; does not import/run tests."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
def git(*args):
    return subprocess.check_output(['git', *args], cwd=root)
head = git('rev-parse', '2d05f138d').decode().strip()
base = git('rev-parse', '9dfd05002').decode().strip()
ready = json.loads((out / 'SOURCE_READY.json').read_text(encoding='utf-8'))
sha = lambda data: hashlib.sha256(data).hexdigest()
changed = git('diff', '--name-only', base, head).decode('utf-8').splitlines()
expected = {'docs/HANDOFF.md', *ready['pins']}
assert set(changed) == expected
assert all(sha(git('show', head + ':' + name)) == pin['candidate_sha256'] for name, pin in ready['pins'].items())
all_paths = git('ls-tree', '-r', '--name-only', head).decode('utf-8').splitlines()
before_paths = git('ls-tree', '-r', '--name-only', base).decode('utf-8').splitlines()
assert {name for name in all_paths if name.startswith('src/')} == {name for name in before_paths if name.startswith('src/')}
inputs = [name for name in all_paths if name == 'pyproject.toml' or name.startswith(('tests/architecture/', 'deps/locks/')) or name in {'tests/conftest.py', 'tests/unit/scaffold/test_layout.py', 'tests/safebox/frozen/test_boundary.py'}]
assert all(git('show', base + ':' + name) == git('show', head + ':' + name) for name in inputs)
selectors = [
    ('tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract', 'Actual native import-linter graph regenerated for changed SafeBox sources; validates project boundary contracts against current source inputs, not Snapshot13c graph.'),
    ('tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree', 'Same real_tree_run must cover actual modules/edges, prevents successful empty/missed graph projection. Uses same fixture rather than author-created favourable graph.'),
    ('tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries', 'New stat/dataclasses imports and existing-sqlite read observer are checked against actual owning-process dependency closure; all other process fixtures/config unchanged.'),
    ('tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src', 'Actual new Data observation class/helper and call from main must remain within existing SafeBox scope grants; no new grant exemption.'),
    ('tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src', 'New frozen dataclass and helper definitions change import-time AST; prove no startup DB operation moved to module import and no new mutable singleton.'),
    ('tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module', 'New path metadata/stat observation is not a new business-clock implementation; actual new source AST must respect host-clock rule with existing exception/config unchanged.')
]
records = []
for selector, why in selectors:
    path, name = selector.split('::')
    raw = git('show', head + ':' + path)
    tree = ast.parse(raw.decode('utf-8'), filename=path)
    matches = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(matches) == 1
    for dec in matches[0].decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
            assert isinstance(dec.args[0], ast.Constant) and 'request' not in dec.args[0].value.split(',')
    records.append({'selector': selector, 'function_AST_sha256': sha(ast.dump(matches[0], include_attributes=False).encode()), 'module_sha256': sha(raw), 'justification': why, 'literal_selector_and_reserved_param_preflight': 'PASS'})
def imports(ref, path):
    tree = ast.parse(git('show', ref + ':' + path).decode('utf-8'))
    return sorted({node.module or '.' for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)} | {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names})
delta = {}
for path in ['src/trader_safebox/ledger.py', 'src/trader_safebox/sbx.py']:
    old, new = set(imports(base, path)), set(imports(head, path))
    delta[path] = {'added_import_module_roots': sorted(new-old), 'removed_import_module_roots': sorted(old-new)}
report = {
    'status': 'READONLY_AFFECTED_ARCHITECTURE_QUALIFICATION_COMPLETE; PROPOSED6_NATIVE_SELECTORS_UNRUN',
    'source': head,
    'base': base,
    'READY_product4pins': 'EXACT committed head matches all4 SOURCE_READY candidates',
    'changed_paths': changed,
    'import_module_delta': delta,
    'input_pin_equality': {'all_src_package_paths': 'EXACT same; no new source module/package', 'architecture_tests_rules_and_linterconfig': 'EXACT', 'pyproject_and_all_dependency_locks': 'EXACT', 'frozen_boundary.py': 'EXACT', 'compared_unchanged_input_files': len(inputs)},
    'input_hashes': {name: sha(git('show', head + ':' + name)) for name in inputs},
    'literal_native_selectors': records,
    'do_not_replay': [
        'No blanket all11 architecture modules. P5 execution/risk/workinglimits/ctl/venue/plans-only fixtures, package-list/scope-grant identity pins, pure lock closures, fixture-door mutants and Core/L0/satellite import tests have unchanged relevant input/declarations and no newly reachable project import edge.',
        'SafeBox exact stdlib/thirdparty closure + AR-SB1/2/3 + TW1 exact file set/hash and frozen policy are already part of the SAME2d05 focused60 run reported by Root: ARM746d17ea PASS/sourceheld/removed; x8659319 still pending at request time. Do not rerun that passed ARM scope without changed inputs or transfer x86 result before terminal evidence.',
        'Source encoding scan has no new text open/decode operation; money-float scan has no new numeric float or money-field declaration; suppression scan has no new production noqa/suppress statement. Their relevant operation sets unchanged; no additional narrow rerun proposed.',
        'Snapshot13c full11/1386EACH is DIFFERENT product source. Its passes are not architecture acceptance for this Phase6 head; only unchanged-input reuse rationale is retained, actual affected6 still requires execution on frozen2d05.'
    ],
    'role_boundaries': 'Core code/package/grants/config/locks unchanged. No FD3/vault/auth/key activation, permissionbooks, Rootpin or separatecontainer topology change; this is ledger DATA/startup refusal only.',
    'qualification_limits': 'No independent native pass claimed by this report. Root schedules exact literal selectors after existing jobs; actualarchive/config/import inputs must match head before/after run, source counts/gates/integratedreview/verifiedmerge still required. No shortcut from focused60 or mergeable status to fullgate.',
    'execution': 'Read committed git objects/source AST/hash only; no product imports, pytest, Docker, router, branch/source/HANDOFF/memory edits. Short2d05/9df initially ambiguous/unresolved; genuine2d05f138d and9dfd05002 resolved from actual task history before proof.'
}
path = out / 'ARCHITECTURE_QUALIFICATION_2d05_READONLY.json'
path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'report_sha256': sha(path.read_bytes()), 'head': head, 'base': base, 'literal_selectors': len(records), 'unchanged_inputs': len(inputs)}))
