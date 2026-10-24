"""Static H4 legacy mapping only: no native imports, pytest, Docker or mutation execution."""
from pathlib import Path
from collections import Counter, defaultdict
import ast
import hashlib
import json

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-RESIDUAL-CLOSURE'
OLD_ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED'
SOURCE = ARCHIVE / 'source'
INVENTORY = ROOT / '.cache/continuation-20261024/h4-inventory/result.json'
inventory = json.loads(INVENTORY.read_text(encoding='utf8'))
manifest = json.loads((ARCHIVE / 'manifest.json').read_text(encoding='utf8'))
old_manifest = json.loads((OLD_ARCHIVE / 'manifest.json').read_text(encoding='utf8'))
assert manifest['head'] == '0431127aa1b6b7889d03898bb63f9b39ac77c50a'
assert manifest['archive_sha256'] == 'f8b3537aebe0bc35a5c46a6a552796ddf3750af65fd042527e1382c954793756'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def provenance(record):
    path = Path(record['path'])
    assert path.exists(), path
    assert sha(path) == record['sha256'], path
    return {'path': str(path), 'sha256': sha(path), 'bytes': path.stat().st_size}

tables = {
    'R13': provenance(inventory['R13']['table']['file']),
    'MV14': provenance(inventory['MV14']['listed_property_table']['file']),
    'MV14b': provenance(inventory['MV14']['MV14b_extended52']['file']),
    'MV14c': provenance(inventory['MV14']['MV14c_report8']['file']),
    'KR1-second': provenance(inventory['KR1']['payload_definition_in_CASES']),
}
original = {task: json.loads(Path(row['path']).read_text(encoding='utf8')) for task, row in tables.items() if task != 'KR1-second'}
kr_script = Path(tables['KR1-second']['path'])
kr_text = kr_script.read_text(encoding='utf8')
environment = {}
def literal(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return environment[node.id]
    if isinstance(node, (ast.List, ast.Tuple)):
        return [literal(item) for item in node.elts]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return literal(node.left) + literal(node.right)
    raise ValueError(type(node).__name__)
cases_node = None
for node in ast.parse(kr_text).body:
    if not isinstance(node, ast.Assign):
        continue
    try:
        value = literal(node.value)
    except (ValueError, KeyError, TypeError):
        continue
    for target in node.targets:
        if isinstance(target, ast.Name):
            environment[target.id] = value
            if target.id == 'CASES':
                cases_node = node
assert cases_node is not None and len(environment['CASES']) == 20
original['KR1-second'] = [dict(id=case[0], path=case[1], scope=case[2], old=case[3], new=case[4], tests=[case[5]],
                                    edit='KR1 second independent named payload ' + case[0], original_CASES_tuple=case)
                          for case in environment['CASES']]
kr_descriptions = {
    'K1-1': 'Equity/reference FX conversion uses the optimistic max instead of the adverse min.',
    'K1-2': 'Exposure/loss FX conversion uses the optimistic min instead of the adverse max.',
    'K1-3': 'A quote is admitted without checking future/age bounds.',
    'K1-4': 'The basis state is forced to OK rather than retaining its measured level.',
    'K1-5': 'The Kraken liquidation maintenance line drops its closing fee.',
    'K1-6': 'The Kraken margin tier is selected by quantity instead of notional.',
    'K1-7': 'Unsupported BTC collateral is admitted to the Kraken wallet modes.',
    'K1-8': 'Continuous hourly funding incorrectly divides its prorated horizon by eight.',
    'K1-9': 'SET-1 stops propagating typed units through a named helper call.',
    'K1-10': 'The Kraken entry mode gate ignores the unified-wallet prohibition.',
    'K1-11': 'The hourly loss reserve uses three hours instead of the explicit horizon.',
    'K1-12': 'Unsupported USDC collateral is admitted to the Kraken wallet modes.',
    'K1-13': 'The adverse FX factor ignores a worse last price.',
    'K1-14': 'FLOW conversion no longer follows the equity/reference factor.',
    'K1-15': 'Hourly funding reserves the absolute prediction instead of the relative prediction.',
    'K1-16': 'The entry mode gate drops per-symbol PnL conversion coverage.',
    'CTX-1': 'Funding cap negation reads the ambient Decimal context instead of copy_negate.',
    'CTX-2': 'Adverse hourly-rate multiplication reads the ambient Decimal context.',
    'CTX-3': 'The open-interest share product reads the ambient Decimal context.',
    'CTX-4': 'Fee-versus-ceiling comparison multiplies under the ambient Decimal context.',
}
for row in original['KR1-second']:
    row['edit'] = kr_descriptions[row['id']]
kr_result_path = Path(provenance(inventory['KR1']['independent_result'])['path'])
kr_result = json.loads(kr_result_path.read_text(encoding='utf8'))
kr_rows = {row['id']: row for row in kr_result['mutations']}
adaptation_path = Path(provenance(inventory['KR1']['payload_adaptation'])['path'])
adaptations = {row['id']: row for row in json.loads(adaptation_path.read_text(encoding='utf8'))}
mv14b_report_path = Path(provenance(inventory['MV14']['MV14b_report'])['path'])
mv14b_reports = {row['id']: row for row in json.loads(mv14b_report_path.read_text(encoding='utf8'))}
mv14b_result_path = Path(provenance(inventory['MV14']['MV14b_results'])['path'])
mv14b_results = {row['id']: row for row in json.loads(mv14b_result_path.read_text(encoding='utf8'))}
r13_log_path = Path(provenance(inventory['R13']['raw_log']['file'])['path'])
r13_log = r13_log_path.read_text(encoding='utf8')

source_cache = {}
referenced_pins = {}
def source(relative):
    if relative not in source_cache:
        path = SOURCE / relative
        digest = sha(path)
        assert digest == manifest['files'][relative], relative
        referenced_pins[relative] = digest
        text = path.read_text(encoding='utf8')
        tree = ast.parse(text, filename=relative)
        scopes = {}
        def walk(node, prefix=()):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    scope = (*prefix, child.name)
                    scopes['.'.join(scope)] = child
                    walk(child, scope)
                else:
                    walk(child, prefix)
        walk(tree)
        source_cache[relative] = text, tree, scopes
    return source_cache[relative]

def scope_text(text, node):
    return ''.join(text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])

def locate_scope(text, scopes, needle, wanted=None):
    choices = []
    for name, node in scopes.items():
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if wanted and name != wanted and not name.endswith('.' + wanted):
            continue
        portion = scope_text(text, node)
        if portion.count(needle) == 1:
            choices.append((node.end_lineno - node.lineno, name, portion, node))
    if choices:
        _, name, portion, node = min(choices)
        return name, portion, node
    if wanted:
        return wanted, '', None
    return None, text, None

def oracle(selector):
    path, name = selector.split('::', 1)
    function_name = name.split('[')[0]
    text, tree, scopes = source(path)
    node = scopes.get(function_name)
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    assertions, raises, visited = [], [], set()
    def collect(function, depth=0):
        if function.name in visited or depth > 4:
            return
        visited.add(function.name)
        for item in ast.walk(function):
            if isinstance(item, ast.Assert):
                assertions.append(ast.get_source_segment(text, item))
            elif isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr == 'raises':
                raises.append(ast.get_source_segment(text, item))
            if isinstance(item, ast.Call) and isinstance(item.func, ast.Name):
                helper = scopes.get(item.func.id)
                if isinstance(helper, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    collect(helper, depth + 1)
    collect(node)
    return {'selector': path + '::' + function_name, 'original_selector': selector,
            'parameter_id_normalization': 'Whole named function selected; original parameter ID preserved as metadata, no collection was performed.' if '[' in name else None,
            'test_path_sha256': referenced_pins[path], 'line': node.lineno,
            'function_ast_sha256': hashlib.sha256(ast.dump(node).encode('utf8')).hexdigest(),
            'decorators': [ast.get_source_segment(text, item) for item in node.decorator_list],
            'assertions': assertions, 'pytest_raises': raises, 'local_test_helper_closure': sorted(visited),
            'expected_real_oracle': 'Designated primary call-phase assertion/DID NOT RAISE, with GREEN current exact selector baseline and no import/collection/setup error; historical exit1 alone is never fresh kill credit.'}

def historical(task, row):
    if task == 'R13':
        return {'log': str(r13_log_path), 'summary': next((line for line in r13_log.splitlines() if line.startswith(row['id'] + ' | ')), ''),
                'credit': 'Historical receipt only, not reclassified or donated to H4.'}
    if task == 'MV14b':
        return {'report': mv14b_reports.get(row['id']), 'result': mv14b_results.get(row['id']),
                'credit': 'Historical exit1 summary is insufficient for fresh causal H4 acceptance.'}
    if task == 'MV14':
        return {'report': next(item for item in original['MV14c'] if item['id'] == row['id']),
                'credit': 'Matching report is duplicate historical provenance only.'}
    result = kr_rows[row['id']]
    return {key: result.get(key) for key in ['status', 'returncode', 'cases', 'failures', 'causal_kind', 'failure_details', 'command', 'node']}

all_rows = []
catalogues = {}
for task in ['R13', 'MV14', 'MV14b', 'KR1-second']:
    prepared = []
    for index, raw in enumerate(original[task]):
        text, tree, scopes = source(raw['path'])
        old = raw['old']
        application_note = 'Exact original payload; current AST scope is named, never a broad file exemption.'
        if task == 'KR1-second' and raw['id'] in adaptations:
            adaptation = adaptations[raw['id']]
            assert adaptation['original_anchor'] == old
            old = adaptation['final_anchor']
            application_note = adaptation['reason'] + '; source-only saved adaptation retained exactly, no numerical formula change.'
        scope, portion, node = locate_scope(text, scopes, old, raw.get('scope'))
        matches = portion.count(old)
        oracles = []
        reasons = []
        if matches != 1:
            reasons.append(f'Current exact scoped anchor count is {matches}, expected1; semantic review required.')
        for selector in raw['tests']:
            if '::' not in selector:
                reasons.append('Module-only selector has no designated named primary: ' + selector)
                continue
            mapped = oracle(selector)
            if mapped is None:
                reasons.append('Named primary function missing in frozen source: ' + selector)
                continue
            if not mapped['assertions'] and not mapped['pytest_raises']:
                reasons.append('Named primary has no resolved assertion/raises witness in its local test-helper closure: ' + selector)
            if mapped['selector'] not in [item['selector'] for item in oracles]:
                oracles.append(mapped)
        # Static candidate parsing only. No bytecode compilation, file mutation or project import.
        syntax = {'parsed': False, 'execution': False}
        if matches == 1:
            if scope and node is not None:
                lines = text.splitlines(keepends=True)
                candidate = ''.join(lines[:node.lineno - 1]) + portion.replace(old, raw['new'], 1) + ''.join(lines[node.end_lineno:])
            else:
                candidate = text.replace(old, raw['new'], 1)
            try:
                ast.parse(candidate, filename=raw['path'])
                syntax = {'parsed': True, 'execution': False,
                          'candidate_text_sha256': hashlib.sha256(candidate.encode('utf8')).hexdigest()}
            except SyntaxError as error:
                reasons.append(f'Static candidate SyntaxError: {error.msg} at line{error.lineno}; cannot credit compile/import failure.')
                syntax['syntax_error'] = {'message': error.msg, 'line': error.lineno}
        prior = historical(task, raw)
        trap = task == 'KR1-second' and raw['id'].startswith('CTX-')
        if trap:
            assert prior['causal_kind'] == 'decimal.Inexact'
            reasons.append('Historical direct numeric oracle intentionally traps decimal.Inexact, not AssertionError/DID NOT RAISE. It is a causal financial-context witness, not import infrastructure, but outside the currently approved assertion-only H4 classifier. Root semantic-policy review pending; no test rewrite or old-kill donation.')
        primary = [item['selector'] for item in oracles]
        record = {'id': f'H4-{task}-{raw["id"]}',
                  'origin': {'task': task, 'id': raw['id'], 'catalogue': tables[task]['path'],
                             'sha256': tables[task]['sha256'], 'row_index': index},
                  'description': raw['edit'], 'requirement': 'P4 PLAN.md:1432-1436 every task list; original ' + task + ' row ' + raw['id'],
                  'path': raw['path'], 'base_sha256': referenced_pins[raw['path']],
                  'application': {'kind': 'scoped_replace', 'scope': scope, 'old': old, 'new': raw['new'], 'expected_matches': 1},
                  'tests': primary, 'primary_nodes': primary, 'namedprimary_nodes': primary,
                  'target_kind': 'python_module', 'status': 'BLOCKED' if reasons else 'READY',
                  'disposition': '; '.join(reasons) if reasons else 'Static application and named assertion oracle mapped only; actual source freeze/baseline/primary-cause review/native execution remain HOLD.',
                  'expected_assertion': {'any_message_contains': []},
                  'original_row': raw, 'original_tests': raw['tests'], 'application_mapping': application_note,
                  'static_anchor_matches': matches, 'whole_file_current_anchor_matches': text.count(old),
                  'scope_AST': None if node is None else {'line': node.lineno, 'end_line': node.end_lineno,
                                                        'sha256': hashlib.sha256(ast.dump(node).encode('utf8')).hexdigest()},
                  'test_oracles': oracles, 'static_syntax': syntax, 'historical_evidence': prior,
                  'fresh_execution_credit': 0, 'actual_execution': False}
        if trap:
            record['historical_semantic_oracle_kind'] = 'EXACT_NUMERIC_RESULT_UNDER_EXPLICIT_INEXACT_TRAP'
            record['classifier_decision'] = 'BLOCKED_ONLY_PENDING_ROOT_NARROW_SEMANTIC_POLICY_REVIEW'
        prepared.append(record)
        all_rows.append(record)
    catalogue = {'schema': 'h4-pack-v1', 'pack_id': 'remaining-legacy-' + task,
                 'source_head': manifest['head'], 'source_manifest_sha256': sha(ARCHIVE / 'manifest.json'),
                 'source_archive_sha256': manifest['archive_sha256'], 'mutations': prepared,
                 'execution': 'HOLD pending root mapping/classifier review and explicit execution release. Corrected 0431127 source is bound; no imports/tests/mutants performed.',
                 'previous_source_provenance': {'head': old_manifest['head'], 'manifest_sha256': sha(OLD_ARCHIVE / 'manifest.json'), 'archive_sha256': old_manifest['archive_sha256'], 'note': 'Pre-closure b909 was never executed by this mapping. Every referenced source/test pin is independently checked unchanged in corrected0431127.'},
                 'input_rows_preserved': len(prepared), 'original_table': tables[task],
                 'legacy_non_mutant_metadata': {'fresh_kill_credit': 0}}
    catalogues[task] = catalogue

# The eight MV14c report rows have byte-identical mutation fields and selectors to MV14.
# Preserve each original report row; never inflate them into another fresh campaign.
witnesses = []
for index, report in enumerate(original['MV14c']):
    row = next(item for item in original['MV14'] if item['id'] == report['id'])
    assert all(report[name] == row[name] for name in ['id', 'edit', 'path', 'old', 'new', 'tests'])
    master = next(item for item in catalogues['MV14']['mutations'] if item['origin']['id'] == report['id'])
    witness = dict(master)
    witness.update({'id': 'H4-MV14c-witness-' + report['id'],
                    'origin': {'task': 'MV14c-report', 'id': report['id'], 'catalogue': tables['MV14c']['path'], 'sha256': tables['MV14c']['sha256'], 'row_index': index},
                    'status': 'EQUIVALENT', 'equivalent_to': master['id'], 'original_row': report,
                    'disposition': 'Exact same path/old/new/tests as the original MV14 row; this report adds historical verified text only. Preserve provenance, execute/credit no separate duplicate row.'})
    witnesses.append(witness)
catalogues['MV14c-witnesses'] = {'schema': 'h4-pack-v1', 'pack_id': 'remaining-legacy-MV14c-witnesses',
                               'source_head': manifest['head'], 'source_manifest_sha256': sha(ARCHIVE / 'manifest.json'),
                               'source_archive_sha256': manifest['archive_sha256'], 'mutations': witnesses,
                               'execution': 'NEVER EXECUTE: equivalent historical witnesses linked to their MV14 originals.',
                               'previous_source_provenance': {'head': old_manifest['head'], 'manifest_sha256': sha(OLD_ARCHIVE / 'manifest.json'), 'archive_sha256': old_manifest['archive_sha256']},
                               'input_rows_preserved': len(witnesses), 'original_table': tables['MV14c']}

groups = defaultdict(list)
for record in all_rows:
    application = record['application']
    signature = (record['path'], application['scope'], application['old'], application['new'])
    groups[signature].append(record['id'])
equivalence_groups = [ids for ids in groups.values() if len(ids) > 1]
for number, ids in enumerate(equivalence_groups, 1):
    for record in all_rows:
        if record['id'] in ids:
            record['same_payload_group'] = f'remaining-kernel-{number}'
            record['same_payload_rows'] = ids
            record['duplicate_policy'] = 'Distinct caller/test oracle rows remain represented. Any future combined execution must prove all named oracles and cannot invent extra H4-own designs.'

for task, catalogue in catalogues.items():
    (OUT / (task + '-static-catalogue.json')).write_text(json.dumps(catalogue, indent=2, ensure_ascii=True) + '\n', encoding='utf8')

summary = {'status': 'STATIC_PROPOSAL_COMPLETE_EXECUTION_HOLD', 'source_head': manifest['head'],
           'source_manifest_sha256': sha(ARCHIVE / 'manifest.json'), 'source_archive_sha256': manifest['archive_sha256'],
           'source_binding': 'Corrected immutable 0431127/1257files bound. Execution remains HOLD pending root review/release; no fresh mutation credit.',
           'source_files': len(manifest['files']),
           'previous_source_provenance': {'head': old_manifest['head'], 'manifest_sha256': sha(OLD_ARCHIVE / 'manifest.json'), 'archive_sha256': old_manifest['archive_sha256']},
           'main_rows': len(all_rows), 'main_states': dict(Counter(row['status'] for row in all_rows)),
           'equivalent_report_rows': len(witnesses), 'total_preserved_input_rows': len(all_rows) + len(witnesses),
           'tables': [{'task': task, 'rows': len(catalogue['mutations']), 'states': dict(Counter(row['status'] for row in catalogue['mutations'])),
                       'path': str(OUT / (task + '-static-catalogue.json')), 'sha256': sha(OUT / (task + '-static-catalogue.json'))}
                      for task, catalogue in catalogues.items()],
           'same_payload_groups': equivalence_groups,
           'blocked': [{'id': row['id'], 'reason': row['disposition']} for row in all_rows if row['status'] == 'BLOCKED'],
           'excluded_obsolete_plan_rows': {'ids': ['M14-9', 'M14-10'],
                                           'reason': 'Not in the preserved implemented tables. P4 PLAN.md:1621 later amendment removes escalation/contagion; never reinstate them to satisfy older MV plan prose.'},
           'original_inventory': {'path': str(INVENTORY), 'sha256': sha(INVENTORY)},
           'historical_inputs': {'KR1_second_result': provenance(inventory['KR1']['independent_result']),
                                 'KR1_payload_adaptation': provenance(inventory['KR1']['payload_adaptation']),
                                 'MV14b_report': provenance(inventory['MV14']['MV14b_report']),
                                 'MV14b_results': provenance(inventory['MV14']['MV14b_results'])},
           'source_referenced_pins': referenced_pins, 'source_referenced_pins_unchanged': True,
           'execution': {'project_imports': 0, 'pytest': 0, 'Docker': 0, 'mutants_executed': 0, 'new_kill_credit': 0, 'product_or_git_edits': 0},
           'next_steps': ['Root review/release of static mappings bound to corrected0431127; every referenced file pin rechecked, not merely a relabeled source head.',
                          'Root review of CTX1..4 exact decimal.Inexact semantic witnesses versus assertion-only classifier; no test rewriting or donated old credit.',
                          'Review exact payload groups before any de-duplication. MV14c8 are exact report copies; other shared-payload rows retain distinct named oracles.',
                          'Run only after explicit root release using strict fresh-child baseline/origin/JUnit/restoration/primary-cause protocol.']}
assert summary['main_rows'] == 102
assert summary['equivalent_report_rows'] == 8
assert all(sha(SOURCE / path) == digest for path, digest in referenced_pins.items())
assert all(sha(OLD_ARCHIVE / 'source' / path) == digest for path, digest in referenced_pins.items())
summary['referenced_pins_identical_to_old_source'] = True
(OUT / 'mapping-summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=True) + '\n', encoding='utf8')
print(json.dumps({'status': summary['status'], 'main_rows': summary['main_rows'], 'main_states': summary['main_states'],
                  'equivalent_report_rows': 8, 'blocked': [row['id'] for row in summary['blocked']],
                  'shared_payload_groups': len(equivalence_groups), 'referenced_pins': len(referenced_pins),
                  'summary_sha256': sha(OUT / 'mapping-summary.json')}))
