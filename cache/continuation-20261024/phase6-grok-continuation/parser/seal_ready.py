"""Seal the three owned files and proposed focused selection; no project imports/tests."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
PATHS = [
    'src/trader_domain/brain_cli.py',
    'tests/unit/brain/test_cli_parsers_grok.py',
    'tests/unit/brain/test_cli_parsers.py',
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path)}


def definitions(path):
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    result = {}

    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                result[name] = node
                walk(node.body, name + '.')

    walk(tree.body)
    return result


def norm(node):
    return ast.dump(node, include_attributes=False)


before_pins = json.loads((OUT / 'before-pins.json').read_text())
after_pins = {p: sha(WT / p) for p in PATHS}
assert all(sha(OUT / 'before' / p) == before_pins[p] for p in PATHS)
source_before = definitions(OUT / 'before' / PATHS[0])
source_after = definitions(WT / PATHS[0])
assert source_before.keys() == source_after.keys()
changed = sorted(n for n in source_before if norm(source_before[n]) != norm(source_after[n]))
assert changed == ['_on_grok_envelope', 'parse_grok_models_status']
codex = sorted(n for n in source_before if 'codex' in n)
assert codex and all(norm(source_before[n]) == norm(source_after[n]) for n in codex)
old_tests = definitions(OUT / 'before' / PATHS[2])
current_tests = definitions(WT / PATHS[2])
assert old_tests.keys() == current_tests.keys()
old_test_changes = sorted(n for n in old_tests if norm(old_tests[n]) != norm(current_tests[n]))
assert old_test_changes == ['test_classify_refuses_a_wrong_call']

new_before = definitions(OUT / 'before' / PATHS[1])
new_after = definitions(WT / PATHS[1])
assert all(norm(new_before[n]) == norm(new_after[n]) for n in new_before)
added_tests = sorted(n for n in new_after if n not in new_before and n.startswith('test_'))
original_test_count = len([n for n in new_before if n.startswith('test_')])
projected_cases = 0
for name, node in new_after.items():
    if not name.startswith('test_'):
        continue
    cases = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            values = decorator.args[1]
            assert isinstance(values, (ast.List, ast.Tuple))
            cases *= len(values.elts)
    projected_cases += cases

selectors = [
    'tests/unit/brain/test_cli_parsers_grok.py',
    'tests/unit/brain/test_cli_parsers.py::test_classify_refuses_a_wrong_call',
    'tests/unit/brain/test_cli_parsers.py::test_the_captured_claude_answer_is_read_field_by_field',
    'tests/unit/brain/test_cli_parsers.py::test_the_captured_agy_envelopes',
    'tests/unit/brain/test_cli_parsers.py::test_agy_has_no_status_command_so_its_status_is_unknown',
]
(OUT / 'native-selection.json').write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
patch = ''.join(''.join(difflib.unified_diff(
    (OUT / 'before' / p).read_text(encoding='utf-8').splitlines(keepends=True),
    (WT / p).read_text(encoding='utf-8').splitlines(keepends=True),
    fromfile='before/' + p, tofile='after/' + p)) for p in PATHS)
(OUT / 'owned-three.patch').write_text(patch, encoding='utf-8')
(OUT / 'after-pins.json').write_text(json.dumps(after_pins, indent=2) + '\n', encoding='utf-8')

receipt = {
    'status': 'THREE_OWNED_FILES_SOURCE_COMPLETE_STATIC_GREEN_NATIVE_PENDING_ROOT_CHECKPOINT',
    'claim': '4ffa940be88abe3d653ff120e866dedfa7139cce',
    'sync_release': 'ROOT confirmed sync47403 EXIT0/no conflicts before all source edits.',
    'worktree': str(WT), 'branch': 'kimi/p6-chatgpt-provider', 'PR': 13,
    'owned_paths': PATHS,
    'before_pins': before_pins, 'after_pins': after_pins,
    'patch': pin(OUT / 'owned-three.patch'),
    'preserved_original_draft': pin(OUT.parent / 'successor-preimages/receipt.json'),
    'production_changes': [
        {'function': '_on_grok_envelope', 'defect': 'modelUsage with more than one model arbitrarily picked the first key as the actual model.',
         'repair': 'Mark BAD_EVENT and keep model_reported None; both key orders have independent negative controls; original single-model capture remains positive.'},
        {'function': 'parse_grok_models_status', 'defect': 'A text containing both captured state lines returned signed_in=True because the success branch won.',
         'repair': 'Accept only one nonconflicting state; both contradictory orders remain unknown with CLI_ERROR, not signed-in.'},
    ],
    'old_boundary_test': 'Registered Grok now asserts parse-provider mismatch; the no-spec refusal remains independently asserted using unregistered Copilot. All previous wrong-exit/clock/agy mismatch controls remain.',
    'new_controls': {
        'all_original_Grok_test_function_ASTs_preserved': original_test_count,
        'new_test_functions': added_tests,
        'original_sample_metadata': 'Original captured session/request UUIDs and actual cost literals replaced with explicitly synthetic values. Captured field shape, token counts and expected structured answer stay; no transcript identities or actual cost figures newly shipped.',
        'coverage': ['nested duplicate keys', 'NaN/Infinity', 'trailing junk', 'nesting cap', 'exact stdout bound+one character',
            'structured answer size', 'Decimal answer precision', 'text/thought cannot replace structured answer',
            'missing/mistyped/unknown stopReason', 'invalid counts stay unknown', 'ambiguous models',
            'contradictory status lines', 'captured whole-line status positives', 'unknown quota and call-signout text'],
    },
    'AST_preservation': {
        'only_changed_existing_production_functions': changed,
        'all_other_existing_production_definitions_exact': len(source_before) - len(changed),
        'Codex_definitions_all_exact': codex,
        'only_changed_original_test_function': old_test_changes,
        'all_other_original_test_definitions_exact': len(old_tests) - len(old_test_changes),
    },
    'static_checks': {
        'ruff_final': {'exit': 0, 'log': pin(OUT / 'ruff-final.log')},
        'format_final': {'exit': 0, 'log': pin(OUT / 'format-final.log'), 'result': '3 files left unchanged'},
        'mypy_strict_final': {'exit': 0, 'log': pin(OUT / 'mypy-final.log'), 'result': '3 source files checked',
            'PYTHONPATH_and_MYPYPATH': str(WT / 'src')},
        'initial_ruff_diagnostics_preserved': pin(OUT / 'ruff-initial.log'),
    },
    'native_plan': {
        'selection': pin(OUT / 'native-selection.json'), 'selectors': selectors,
        'projected_from_literal_parametrize_AST_only': {'Grok_cases': projected_cases, 'old_direct_boundary_controls': 4,
            'expected_union': projected_cases + 4, 'not_actual_collection_or_pass_credit': True},
        'reason': 'Only first execution of preserved+new Grok tests plus the changed registered/no-spec boundary and direct old Claude/agy output/status dispatcher controls. No full2327 replay; Codex parser AST is exact.',
        'release': 'Root commits/checkpoints/freezes coherent source first, then owns native run allocation/release.',
    },
    'remaining_honest_limits': [
        'No Grok quota/failure-call sign-out strings were captured; unknown calls remain CLI_ERROR without reset or fabricated auth reason.',
        'Grok captured JSON envelope has no actual tool-event surface. No guessed field or fictional actual tool-event mutation proof added; argv restriction/prep and later runtime observation remain separate.',
        'Source and static checks alone are not native acceptance/full Phase6 gate or account readiness.',
    ],
    'tests_or_native_executed_by_agent': 0, 'Git_actions': 0, 'provider_calls': 0,
    'credential_or_auth_file_reads': 0, 'other_owner_files_edited': 0,
    'phase6_acceptance': False,
}
path = OUT / 'source-ready.json'
path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': pin(path), 'after_pins': after_pins, 'Grok_test_functions': original_test_count + len(added_tests),
                  'projected_native_cases_not_run': projected_cases + 4, 'preserved_Codex_definitions': len(codex)}, indent=2))
