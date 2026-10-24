"""Assemble review-only schema from preserved tables and exact semantic mappings."""
from pathlib import Path
import ast
import copy
import hashlib
import json

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED/source'
partial = json.loads((HERE / 'catalogue.partial.json').read_text(encoding='utf8'))
mapping = json.loads((HERE / 'semantic-mappings.proposed.json').read_text(encoding='utf8'))
overrides = {row['id']: row for row in mapping['proposals']}
rename = {key: row for row in mapping['renamed_primary_selectors'] for key in row['ids']}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def scopes(text):
    result = {}
    def walk(node, prefix=()):
        for item in ast.iter_child_nodes(node):
            if isinstance(item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified = (*prefix, item.name)
                result['.'.join(qualified)] = item
                walk(item, qualified)
            else:
                walk(item, prefix)
    walk(ast.parse(text))
    return result

rows = []
missing_oracles = []
for original in partial['mutations']:
    row = copy.deepcopy(original)
    override = overrides.get(row['id'])
    row['original_tests'] = row['tests']
    if override:
        for name in ['path', 'base_sha256', 'application']:
            row[name] = override[name]
        row['semantic_mapping'] = {name: override[name] for name in ['mapping_kind', 'semantic_mapping', 'original_path', 'original_anchor_matches']}
    else:
        row['semantic_mapping'] = {'mapping_kind': 'EXACT_ORIGINAL_UNIQUE_ANCHOR',
                                   'semantic_mapping': 'Original table old/new bytes still match exactly once in this frozen source. No old result is credited as a fresh H4 kill.'}
    if row['id'] in rename:
        row['primary_nodes'] = [rename[row['id']]['new']]
        row['semantic_mapping']['selector_rename'] = rename[row['id']]
    row['tests'] = row['primary_nodes']
    body = (SOURCE / row['path']).read_text(encoding='utf8')
    scope = row['application']['scope']
    selected = body
    if scope:
        node = scopes(body)[scope]
        selected = ''.join(body.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
        row['current_scope'] = {'qualified': scope, 'line': node.lineno, 'end_line': node.end_lineno,
                                'ast_sha256': hashlib.sha256(ast.dump(node).encode('utf8')).hexdigest()}
    matches = selected.count(row['application']['old'])
    assert matches == 1, (row['id'], matches)
    row['current_anchor_count'] = matches
    row['whole_file_current_anchor_count'] = body.count(row['application']['old'])
    row['test_oracles'] = []
    for selector in row['primary_nodes']:
        path, name = selector.split('::')
        text = (SOURCE / path).read_text(encoding='utf8')
        names = scopes(text)
        node = names[name]
        assertions = []
        raises = []
        visited = set()
        def collect(function, depth=0):
            if function.name in visited or depth > 3:
                return
            visited.add(function.name)
            assertions.extend(ast.get_source_segment(text, item) for item in ast.walk(function) if isinstance(item, ast.Assert))
            raises.extend(ast.get_source_segment(text, item) for item in ast.walk(function) if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr == 'raises')
            for call in ast.walk(function):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and isinstance(names.get(call.func.id), (ast.FunctionDef, ast.AsyncFunctionDef)):
                    collect(names[call.func.id], depth + 1)
        collect(node)
        row['test_oracles'].append({'selector': selector, 'path_sha256': sha(SOURCE / path),
                                    'function_line': node.lineno, 'function_ast_sha256': hashlib.sha256(ast.dump(node).encode('utf8')).hexdigest(),
                                    'assertions': assertions, 'pytest_raises': raises, 'local_test_helper_closure': sorted(visited),
                                    'expected_real_oracle': 'A designated named primary must fail at call phase with an actual assertion or DID NOT RAISE caused by this exact mutation; errors/import/compile/collection failures never count.'})
        if not assertions and not raises:
            missing_oracles.append({'id': row['id'], 'selector': selector})
    assert row['primary_nodes'], row['id']
    row['status'] = 'BLOCKED'
    row['disposition'] = 'MAPPED_REVIEW_PROPOSAL: execution withheld pending root review, current full-gate closure and later immutable source freeze. No mutation or pytest run by this catalogue preparation.'
    row['compile_import_sensitive'] = row['id'] in mapping['compile_import_sensitive_review_required']
    row['target_kind'] = 'source_text' if row['id'] == 'R0.M4' else row['target_kind']
    row['expected_assertion'] = {'any_message_contains': []}
    row['execution_credit'] = 0
    rows.append(row)

catalogue = {key: partial[key] for key in ['schema', 'pack_id', 'source_head', 'source_manifest_sha256', 'source_archive_sha256', 'source_files', 'original_tables']}
catalogue.update({'status': 'REVIEW_PROPOSAL_206_MAPPED_EXECUTION_HOLD_PRE_CLOSURE_SOURCE',
                  'mutations': rows, 'summary': {'original_rows': len(rows), 'exact_original_unique': 182,
                                               'semantic_or_scoped_mappings': 24, 'renamed_selector_rows': 3,
                                               'r8_final_rows': 27, 'all_scoped_current_anchor_counts': 1,
                                               'missing_primary_nodes': 0, 'missing_assertion_or_raises_oracle': missing_oracles,
                                               'distinct_primary_selectors': len({node for row in rows for node in row['tests']}),
                                               'fresh_mutant_executions': 0, 'new_pytest_runs': 0,
                                               'source_files_unchanged_at_partial_preparation': partial['source_pin_mismatches'] == []},
                  'limitations': ['Current b909 source is intentionally pre-gate-closure. Retarget to the later root-approved immutable archive before any execution.',
                                  'Every row is BLOCKED until explicit root review/release; this is not a kill report or acceptance.',
                                  'Historical log assertions identify candidates only; current exact selectors need fresh per-selector GREEN baselines under the strict harness.',
                                  'R2-M4/M4b now share one canonical sorting kernel but retain distinct record and intent-id oracles. They are not two new H4-own mutation designs.',
                                  'No old stale patch, amendment or refactor was waived. All206 original rows remain represented; R8 older18 never truncates FINAL27.']})
(HERE / 'catalogue.json').write_text(json.dumps(catalogue, indent=2, ensure_ascii=True) + '\n', encoding='utf8')
print(json.dumps({'status': catalogue['status'], 'summary': catalogue['summary'], 'sha256': sha(HERE / 'catalogue.json')}))
