from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
SO = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1'
N = SO / 'DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1'
X = Path('\\\\?\\' + str(N))
HEAD = '3bd64d42e0147cd92269b4f8872df09995c22b68'
BASE = '71d38b496e9c40eaf6ee121247aee7cf42b95872'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout
def source(ref, name):
    return git('show', ref + ':' + name).decode('utf-8')
def put(name, value):
    raw = (json.dumps(value, indent=2) + '\n').encode('utf-8')
    target = X / name
    assert not target.exists()
    target.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()
packet_raw = (X / 'CLONE_FRESH_FROZEN.json').read_bytes()
assert hashlib.sha256(packet_raw).hexdigest() == '403b91c7e17597e11f45d3c516f32721e7b135c9daf5f82c7237f7a02729ae06'
assert set(git('diff', '--name-only', BASE, HEAD).decode().splitlines()) == {'AGENTS.md', 'docs/HANDOFF.md', 'src/trader_domain/market_source.py', 'tests/unit/risk/test_market_source_quality_copy.py'}
old = ast.parse(source(BASE, 'src/trader_domain/market_source.py'))
new = ast.parse(source(HEAD, 'src/trader_domain/market_source.py'))
changes = []
for node in ast.walk(old):
    if isinstance(node, ast.FunctionDef) and node.name == '_clone':
        candidates = [item for item in ast.walk(node) if isinstance(item, ast.Assign) and ast.unparse(item) == 'hints = get_type_hints(kind)']
        assert len(candidates) == 1
        candidates[0].value = ast.parse('dict(kind.__annotations__)', mode='eval').body
        changes.append(node.name)
assert changes == ['_clone']
assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
TEST = 'tests/unit/risk/test_market_source_quality_copy.py'
before = ast.parse(source(BASE, TEST))
after = ast.parse(source(HEAD, TEST))
old_defs = {node.name: ast.dump(node, include_attributes=False) for node in before.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
new_defs = {node.name: ast.dump(node, include_attributes=False) for node in after.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
assert all(new_defs[name] == value for name, value in old_defs.items())
new_names = set(new_defs) - set(old_defs)
assert new_names == {'test_all_original_clone_dataclasses_have_fresh_complete_resolved_own_hints', 'test_original_book_level_alias_is_not_expanded_by_full_hint_resolution', 'test_actual_nested_row_clone_avoids_hint_resolution_without_skipping_strict_copy', 'test_actual_nested_clone_metadata_damage_refuses_before_getter_and_restores'}
assert source(BASE, 'tests/unit/service/test_native_paper_order_records.py') == source(HEAD, 'tests/unit/service/test_native_paper_order_records.py')
review = {'head': HEAD, 'base': BASE, 'tree': git('rev-parse', HEAD + '^{tree}').decode().strip(), 'reviewer': 'Root nonauthor', 'status': 'CLOSED0_SOURCE_ONLY', 'scope': 'Exact one _clone assignment after unchanged 36-kind admission; no runtime acceptance', 'whole_product_AST_inverse': True, 'old_test_definition_AST_exact': len(old_defs), 'new_literal_test_functions': sorted(new_names), 'new_declared_cases': 43, 'whole_declared_cases': 126, 'all_other_product_and_PAGE_whole_bytes_held': True, 'rules': 'Only AGENTS rule88 added: all36 equality and PEP695 alias runtime checks mandatory', 'preserved': ['Original fields/_typed/getattr/strict constructors/same_native/exceptions', 'Existing quality codecs and Store independent copies', 'Original class/field/getter currentness, Root/CAS/Clock/61 peers and deadlines'], 'required_actual': ['All36 actual native full hints equivalence and PEP695 Level identity/nonexpansion', 'Nested instrument/schedule real hint counts, damage refusal/donor0/restore/detachment', 'Entire old83 affected by generic constructor input change, so first whole126 justified', 'Only if controls GREEN original unchanged costOFF financial PAPER1 once on same source'], 'prior_failure_preserved': 'f06b475b531f41cf879b07516a0cbf1745db4472c016c4d3ad4a246749d45149', 'not_claimed': ['Performance benefit', 'Sufficient readiness', 'Accepted order/fill/default/recovery', 'Full phase/gate/merge/deploy acceptance']}
print('REVIEW_SHA', put('ROOT_CLONE_FRESH_SOURCE_REVIEW.json', review))
print('SELECTOR_SHA', put('whole_affected126.json', [TEST]))
print('PAPER_SHA', put('original_paper_case.json', ['tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt']))
print('N_REL', N.relative_to(R).as_posix())
