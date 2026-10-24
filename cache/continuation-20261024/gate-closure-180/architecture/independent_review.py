"""Independent static/XML evidence audit; no project imports, tests or code changes."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
WORK = ROOT / '.claude/worktrees/codex-phase4-integration'
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED/source'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def dump(node):
    return ast.dump(node, include_attributes=False)
expected = {'tests/architecture/test_venue_static.py': '087f1c4d6a50b973c0d38c2b9f03c1891209831fede66a76845ae4c1660d2ef3',
            'tests/unit/ctl/test_market_scope.py': '319edeb6b1a7305268bc2b2f4f86cc8683f50cd7e43dae7617069b51e9c7f00e'}
assert {name: sha(WORK / name) for name in expected} == expected
modules = {}
function_proof = {}
for relative in expected:
    old = ast.parse((OUT / ('before-' + Path(relative).name)).read_text(encoding='utf8'))
    new = ast.parse((WORK / relative).read_text(encoding='utf8'))
    modules[relative] = old, new
    defs = lambda tree: {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))}
    old_defs, new_defs = defs(old), defs(new)
    changes = sorted(name for name in old_defs if dump(old_defs[name]) != dump(new_defs[name]))
    function_proof[relative] = {'original_defs': len(old_defs), 'unchanged_original_defs': len(old_defs) - len(changes),
                                'changed_original_defs': changes, 'added_defs': sorted(set(new_defs) - set(old_defs))}
assert function_proof['tests/architecture/test_venue_static.py']['changed_original_defs'] == ['_branches', 'scan_branches']
assert function_proof['tests/unit/ctl/test_market_scope.py']['changed_original_defs'] == ['test_no_other_module_of_src_holds_a_stream_host_or_a_rest_host_of_the_market_group', 'test_the_two_stream_hosts_are_written_once_each_and_in_one_file']
old, new = modules['tests/architecture/test_venue_static.py']
find = lambda tree, name: next(node for node in tree.body if getattr(node, 'name', None) == name)
before_branch = find(old, '_branches')
projected = copy.deepcopy(find(new, '_branch_nodes'))
projected.name = before_branch.name
projected.returns = copy.deepcopy(before_branch.returns)
projected.body[0] = copy.deepcopy(before_branch.body[0])
for node in ast.walk(projected):
    if isinstance(node, ast.Yield):
        assert isinstance(node.value, ast.Tuple)
        assert dump(node.value.elts[1]) == dump(ast.Name(id='node', ctx=ast.Load()))
        node.value.elts[1] = ast.Attribute(value=ast.Name(id='node', ctx=ast.Load()), attr='lineno', ctx=ast.Load())
assert dump(projected) == dump(before_branch)
wrapper = find(new, '_branches')
expected_wrapper = ast.parse('def _branches(tree):\n    for scope, node, value in _branch_nodes(tree):\n        yield scope, node.lineno, value\n').body[0]
assert dump(wrapper.body[1]) == dump(expected_wrapper.body[0])
assignments = lambda tree: {node.target.id: node for node in tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)}
assert dump(assignments(old)['GUARDED_BRANCHES']) == dump(assignments(new)['GUARDED_BRANCHES'])
guarded = assignments(new)['GUARDED_BRANCHES'].value
assert isinstance(guarded, ast.Call) and isinstance(guarded.args[0], ast.Set)
assert len(guarded.args[0].elts) == 15

def xml_cases(relative):
    nodes = list(ET.parse(OUT / relative).getroot().iter('testcase'))
    ids = {node.attrib['classname'] + '::' + node.attrib['name'] for node in nodes}
    return nodes, ids
red, red_ids = xml_cases('precision-red.xml')
current, current_ids = xml_cases('typed-final.xml')
legacy, legacy_ids = xml_cases('pre-review-74-pass/venue.xml')
assert len(red) == len(red_ids) == 10
assert all(node.find('failure') is not None and node.find('error') is None and node.find('skipped') is None for node in red)
assert all('assert ' in node.find('failure').attrib.get('message', '') for node in red)
assert len(current) == len(current_ids) == 30
assert len(legacy) == len(legacy_ids) == 74
assert all(all(node.find(kind) is None for kind in ['failure', 'error', 'skipped']) for node in [*current, *legacy])
assert red_ids <= current_ids
assert len(legacy_ids & current_ids) == 20
assert len(legacy_ids | current_ids) == 84
manifest = json.loads((ARCHIVE.parent / 'manifest.json').read_text(encoding='utf8'))
production_pins = {path: sha(WORK / path) for path in manifest['files'] if path.startswith('src/')}
assert all(digest == manifest['files'][path] for path, digest in production_pins.items())
unchanged_paths = ['tests/architecture/rules/scope.py', 'tests/architecture/rules/scope_mv.py', 'src/trader/adapters/okx/settings.py', 'src/trader/adapters/bybit/settings.py', 'src/trader_domain/risk_verify.py']
unchanged_pins = {path: sha(WORK / path) for path in unchanged_paths}
assert all(digest == manifest['files'][path] for path, digest in unchanged_pins.items())
final_result = json.loads((OUT / 'typed-final-result.json').read_text(encoding='utf8'))
assert final_result['before_pins'] == final_result['after_pins'] == expected
assert all(row['exit_code'] == 0 for row in final_result['results'])
producer = json.loads((OUT / 'final-verification.json').read_text(encoding='utf8'))
assert producer['owned_source_sha256'] == expected
previous = json.loads((OUT / 'handoff-independent-review.initial.json').read_text(encoding='utf8'))
for finding in previous['findings']:
    finding['status'] = 'CLOSED_BY_FROZEN_NARROW_REPAIR_AND_CAUSAL_NEGATIVES'
result = {'status': 'CLOSED', 'issues': [], 'source_sha256': expected,
          'scope': 'Independent static/read-only final review. No project imports, fresh tests, mutants, source or Git edits by this review.',
          'resolved_findings': previous['findings'], 'function_AST_proof': function_proof,
          'ordinary_guarded_sites': {'count': 15, 'exact_original_table_AST_retained': True,
                                     'original_detector_AST_exact_after_node_to_lineno_projection': True,
                                     'original_three_tuple_API_retained': True,
                                     'typed_registration_does_not_overlap_original_sites': True},
          'typed_exception': {'registration': '(src/trader_domain/risk_verify.py,approval_pool_requirement_usd), operand model, subject spec, exact set BYBIT_LINEAR/OKX_SWAP',
                              'binding': 'Exactly one unaliased module import from trader_domain.venues; module writes/imports/definitions and local args/imports/stores/except/pattern/definitions cannot shadow MarginModel/type.',
                              'lineage': 'Exactly one earlier native type guard and one earlier same-subject field binding; model/spec overwrites rejected; wrong file/function/member set and missing/late checks remain negative.',
                              'precision': 'Exemption set contains the exact ast.Compare object. Other comparisons on the same line and same operand are not exempt.',
                              'raw_causal_precision_controls': {'before_actual_assertion_failures': 10, 'before_errors': 0, 'after_current_typed_passes': 30}},
          'market_scope': previous['market_scope_review'], 'unchanged_source_pins': unchanged_pins,
          'production_all_unchanged_against_b909': {'count': len(production_pins), 'mismatches': []},
          'producer_windows_union': {'unique': 84, 'reused_unchanged_ordinary': 54, 'current_final_typed': 30,
                                     'overlap_of_old74_and_current30': 20, 'fresh_runs_by_this_review': 0,
                                     'causal_reuse_limit': 'Original generic branch detector is exactly the old AST after node/lineno projection; wrapper retains API; original tests/table/guards unchanged. Native final whole selected union still required.'},
          'Windows_ctl': {'functional_credit': 0, 'status': 'INFRA_FCNTL_COLLECTION_PRESERVED'},
          'acceptance': 'Native Linux required selected scanner/ctl controls remain parent-owned and pending. This receipt closes only bounded source review.',
          'evidence_sha256': {path: sha(OUT / path) for path in ['final-verification.json', 'production-free.patch', 'precision-red.xml', 'typed-final.xml', 'typed-final-result.json', 'pre-review-74-pass/venue.xml', 'handoff-independent-review.initial.json']}}
assert {name: sha(WORK / name) for name in expected} == expected
(OUT / 'handoff-independent-review.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
print(json.dumps({'status': result['status'], 'issues': result['issues'], 'source_sha256': expected,
                  'Windows_distinct_union': 84, 'production_files': len(production_pins), 'receipt_sha256': sha(OUT / 'handoff-independent-review.json')}))
