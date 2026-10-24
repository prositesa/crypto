"""Seal four authorized B5 files and precise AST/reuse boundary; no project imports/tests."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
BASE = Path(__file__).resolve().parent
FILES = ['src/trader_domain/brain_specs.py', 'tests/unit/brain/test_specs_codex.py',
         'tests/unit/brain/test_specs.py', 'tests/safebox/attestd/test_spawn_profile.py']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def parsed(path):
    return ast.parse(path.read_text(encoding='utf-8'))


def canonical(node):
    return ast.dump(node, include_attributes=False)


def definitions(tree):
    return {node.name: canonical(node) for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


before = load(BASE / 'preimage/pins.json')
static = load(BASE / 'static-r1/receipt.json')
assert static['status'] == 'STATIC_PASS'
for path in FILES:
    assert sha(BASE / 'preimage' / path) == before[path]
    assert sha(WT / path) == static['source_files'][path]
old = parsed(BASE / 'preimage' / FILES[0])
new = parsed(WT / FILES[0])
assert definitions(old) == definitions(new)


def argv_assignment(tree):
    return next(node for node in tree.body if isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name) and node.target.id == 'CODEX_ARGV')


old_argv = argv_assignment(old)
new_argv = argv_assignment(new)
assert ast.literal_eval(new_argv.value) == ast.literal_eval(old_argv.value)[:-2]
assert ast.literal_eval(old_argv.value)[-2:] == ('-o', '{last_file}')
reversed_tree = copy.deepcopy(new)
removed = []
for index in reversed(range(len(reversed_tree.body))):
    node = reversed_tree.body[index]
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in {
        'DECIDERS_PROFILE_SHA256', 'DECIDERS_SUBSET_SHA256'
    }:
        assert isinstance(reversed_tree.body[index + 1], ast.Expr)
        removed.append(node.target.id)
        del reversed_tree.body[index:index + 2]
assert len(removed) == 2
reversed_tree.body[0] = copy.deepcopy(old.body[0])
position = reversed_tree.body.index(argv_assignment(reversed_tree))
old_position = old.body.index(old_argv)
reversed_tree.body[position] = copy.deepcopy(old_argv)
reversed_tree.body[position + 1] = copy.deepcopy(old.body[old_position + 1])
assert canonical(reversed_tree) == canonical(old)

test_changes = {}
for path in FILES[1:]:
    old_defs = definitions(parsed(BASE / 'preimage' / path))
    new_defs = definitions(parsed(WT / path))
    test_changes[path] = {
        'unchanged': sorted(name for name in old_defs if name in new_defs and old_defs[name] == new_defs[name]),
        'removed_or_renamed': sorted(old_defs.keys() - new_defs.keys()),
        'changed_same_name': sorted(name for name in old_defs.keys() & new_defs.keys()
                                    if old_defs[name] != new_defs[name]),
        'added_or_renamed': sorted(new_defs.keys() - old_defs.keys()),
    }
assert not test_changes[FILES[2]]['removed_or_renamed'] and not test_changes[FILES[2]]['changed_same_name']
assert test_changes[FILES[1]]['removed_or_renamed'] == [
    'test_render_argv_replaces_the_three_placeholders',
    'test_the_argument_template_is_the_captured_production_flag_set',
]
assert not test_changes[FILES[1]]['changed_same_name']
assert test_changes[FILES[3]]['removed_or_renamed'] == [
    'test_each_copied_fact_matches_b5_except_the_explicit_codex_no_file_amendment'
]
assert not test_changes[FILES[3]]['changed_same_name']
proposal = load(ROOT / '.cache/continuation-20261024/p6-b5-subset-proposal/proposal.json')
preserved = {}
for path, record in proposal['source_pins_before_claim'].items():
    if path not in FILES:
        assert sha(WT / path) == record['sha256'], path
        preserved[path] = record['sha256']
pins = {path: sha(WT / path) for path in FILES}
frozen = BASE / 'frozen'
assert not frozen.exists()
for path in FILES:
    destination = frozen / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes((WT / path).read_bytes())
    assert sha(destination) == pins[path]
selection = [
    'tests/unit/brain/test_specs_codex.py::test_the_argument_template_is_the_captured_flag_set_with_the_no_file_amendment',
    'tests/unit/brain/test_specs_codex.py::test_render_argv_replaces_only_the_model_and_schema_placeholders',
    'tests/unit/brain/test_specs_codex.py::test_codex_answers_through_jsonl_instead_of_a_provider_writable_file',
    'tests/unit/brain/test_specs_codex.py::test_no_codex_token_is_a_never_flag_and_the_sandbox_is_never_widened',
    'tests/unit/brain/test_specs.py::test_the_authoritative_decider_profile_bytes_are_pinned',
    'tests/unit/brain/test_specs.py::test_every_b5_execution_field_is_an_exact_subset_of_the_frozen_profile',
    'tests/unit/brain/test_specs.py::test_the_canonical_execution_subset_is_pinned_independently',
    'tests/safebox/attestd/test_spawn_profile.py::test_each_copied_fact_matches_the_b5_subset_exactly',
]
for node in selection:
    path, name = node.split('::')
    assert name in definitions(parsed(WT / path))
    function = next(n for n in parsed(WT / path).body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert not function.decorator_list
native = {'status': 'FROZEN_NATIVE_PLAN_ONLY_NOT_EXECUTED', 'selectors': selection,
          'expected_cases_static': 8, 'source_pins': pins,
          'no_whole_cohort_replay': 'No2327/145/97/70/128 reruns; root coordinates native checkpoint.'}
(BASE / 'native-selection.json').write_text(json.dumps(native, indent=2, sort_keys=True) + '\n', encoding='utf-8')
patch = ''.join(''.join(difflib.unified_diff(
    (BASE / 'preimage' / path).read_text(encoding='utf-8').splitlines(keepends=True),
    (WT / path).read_text(encoding='utf-8').splitlines(keepends=True),
    fromfile='a/' + path, tofile='b/' + path)) for path in FILES)
(BASE / 'owned4.patch').write_text(patch, encoding='utf-8')
receipt = {
    'status': 'FROZEN_SOURCE4_STATIC_PASS_NATIVE_PENDING',
    'claim': {'PR13': '3327df188', 'canonical': '04b03b87', 'sync': '54213 EXIT0/up2/conflicts0'},
    'before_pins': before, 'owned_pins': pins, 'preserved_dependency_pins': preserved,
    'static': {'path': str(BASE / 'static-r1/receipt.json'), 'sha256': sha(BASE / 'static-r1/receipt.json')},
    'production_AST': {'all_classes_and_functions_exact': len(definitions(old)),
                       'whole_module_exact_after_reversing_declared_delta': True,
                       'declared_delta': 'Top module provenance doc; two literal static SHA pins+their docs; CODEX_ARGV removes ONLY -o/{last_file}; argv provenance doc.'},
    'test_AST_changes': test_changes,
    'native_selection': {'path': str(BASE / 'native-selection.json'), 'sha256': sha(BASE / 'native-selection.json'), 'expected_cases_static': 8},
    'profile_sha256': 'c7cbf963025510fc72314275c960d308eff6743dd907d62c132b5849b63e3c61',
    'subset_sha256': '70c2f09de2a2cffadc893487580b8176322d4689b5cadc03732109a47c3bb88b',
    'root_only_MANIFEST_update': {'path': 'src/trader_safebox/data/MANIFEST.toml',
                                  'existing_FILE': FILES[3], 'new_sha256': pins[FILES[3]]},
    'retention': 'Frozen SI8 native149 remains source-bound; only its one temporary cross-comparison case is changed and included in new8. All other SI8 production/data and tests exact. Prior provider/parser/prep/B6 cohorts not rerun.',
    'runtime_guards': 'No source SAFE_BOX import/read, provider ABI change, release tree pin, execution backend, episode/kind/PROBE guess or new authority.',
    'pytest_runs': 0, 'native_runs': 0, 'Git_or_docs_edits': 0,
}
destination = BASE / 'source-ready.json'
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'path': str(destination), 'sha256': sha(destination),
                  'owned_pins': pins, 'native_selection_sha256': sha(BASE / 'native-selection.json'),
                  'all_production_defs_exact': len(definitions(old))}, indent=2))
