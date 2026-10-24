from pathlib import Path
import ast
import copy
import datetime
import difflib
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
EV = ROOT / '.cache/continuation-20261024/h3-recovery'
WT = ROOT / '.claude/worktrees/codex-p4-h3'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
read = lambda job: json.loads((EV / job / 'receipt.json').read_text(encoding='utf-8'))
pins = read('ruff-frozen-r2')['after']

def functions(tree):
    result = {}
    def visit(parent, prefix=''):
        for node in getattr(parent, 'body', []):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[name] = node
                visit(node, name + '.')
    visit(tree)
    return result

allowed = {
    'risk_evaluate.py': {'_scheduled', '_GateRun.held_instruments', '_GateRun.sessions',
                         '_GateRun.run', '_EntryCase._risk_fraction'},
    'risk_verify.py': {'_RawGates._quality', '_RawGates._instrument', '_Check._brake'},
}
changed, unchanged, patch = {}, {}, []
for filename, expected in allowed.items():
    oldpath = EV / 'baseline' / filename
    newpath = WT / 'src/trader_domain' / filename
    old, new = [ast.parse(path.read_text(encoding='utf-8')) for path in (oldpath, newpath)]
    before, after = functions(old), functions(new)
    actual = {name for name in after if name not in before or dump(before[name]) != dump(after[name])}
    assert actual == expected, (filename, actual)
    changed[filename] = sorted(actual)
    unchanged[filename] = sum(name in after and dump(node) == dump(after[name]) for name, node in before.items())
    normalized = copy.deepcopy(new)
    def restore(parent, prefix=''):
        keep = []
        for node in parent.body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                if name in expected:
                    if name in before:
                        keep.append(copy.deepcopy(before[name]))
                    continue
                if isinstance(node, ast.ClassDef):
                    restore(node, name + '.')
            keep.append(node)
        parent.body = keep
    restore(normalized)
    normalized.body = [node for node in normalized.body
        if not (isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == '_ROUND_THE_CLOCK' for target in node.targets))
        and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value.startswith('The underlyings that trade around the clock'))]
    for node in normalized.body:
        if isinstance(node, ast.ImportFrom) and node.module == 'trader_domain.contract_family':
            node.names = [name for name in node.names if name.name != 'UnderlyingKind']
    assert dump(normalized) == dump(old), filename
    patch.extend(difflib.unified_diff(oldpath.read_text(encoding='utf-8').splitlines(keepends=True), newpath.read_text(encoding='utf-8').splitlines(keepends=True), fromfile='frozen180/' + filename, tofile='H3-final/' + filename))

original_test = EV / 'baseline/test_hardening_gates.py'
final_test = WT / 'tests/unit/risk/test_hardening_gates.py'
assert original_test.stat().st_size == 53479
assert sha(original_test) == 'd7ef0e9bcec48105c61e46d6aef11ea2ad9fbf51078632cddf7ce1c3be4ea8a3'
old, new = [ast.parse(path.read_text(encoding='utf-8')) for path in (original_test, final_test)]
before, after = functions(old), functions(new)
new_test = 'test_a_scheduled_underlying_keeps_the_session_risk_brake'
strengthened = {'test_a_stale_or_future_spec_refuses', 'test_a_scheduled_underlying_is_session_gated_whatever_its_family_says'}
assert set(after) - set(before) == {new_test}
assert {name for name in before if dump(before[name]) != dump(after[name])} == strengthened
for name in strengthened:
    normalized = copy.deepcopy(after[name])
    positions = [i for i, node in enumerate(normalized.body) if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'raw' for t in node.targets)]
    assert len(positions) == 1
    at = positions[0]
    assert isinstance(normalized.body[at + 1], ast.Assert)
    del normalized.body[at:at + 2]
    assert dump(normalized) == dump(before[name])
for rel, expected in pins.items():
    assert sha(WT / rel) == expected
production = read('baseline-windows-r1')['source_pins_before']
assert sorted(rel for rel, expected in production.items() if sha(WT / rel) != expected) == ['src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py']

full = read('final-h3-windows')
direct = read('d17-after-and-direct-windows')
d17 = read('d17-both-sides-after-windows')
assert full['counts'] == {'PASS': 165, 'FAIL': 0, 'ERROR': 0, 'SKIP': 0}
assert direct['counts'] == {'PASS': 17, 'FAIL': 0, 'ERROR': 0, 'SKIP': 0}
assert d17['counts'] == {'PASS': 12, 'FAIL': 0, 'ERROR': 0, 'SKIP': 0}
union = {item['nodeid']: {'result': 'PASS', 'evidence': 'final-h3-windows/junit.xml'} for item in full['cases']}
oldnodes = set(union)
for item in direct['cases']:
    if item['nodeid'] in oldnodes:
        union[item['nodeid']] = {'result': 'PASS', 'evidence': 'd17-after-and-direct-windows/junit.xml'}
for item in d17['cases']:
    union[item['nodeid']] = {'result': 'PASS', 'evidence': 'd17-both-sides-after-windows/junit.xml'}
assert len(union) == 177
assert sum(item['evidence'].startswith('d17-after-and-direct') for item in union.values()) == 11
origins = json.loads((EV / 'd17-both-sides-after-windows/module-origins.json').read_text(encoding='utf-8'))
for rel, name in [('src/trader_domain/risk_evaluate.py', 'trader_domain.risk_evaluate'), ('src/trader_domain/risk_verify.py', 'trader_domain.risk_verify'), ('tests/unit/risk/test_hardening_gates.py', 'tests.unit.risk.test_hardening_gates')]:
    assert origins[name]['sha256'] == pins[rel] and Path(origins[name]['path']) == WT / rel
mutation = json.loads((EV / 'mutations/campaign-r2/result.json').read_text(encoding='utf-8'))
assert len(mutation['mutants']) == 7 and mutation['execution_copy_fully_restored']
selection = {'status': 'H3_NATIVE_SELECTION_EXACT177_UNIQUE_RECOVERED_AND_NEW_CASES',
    'nodeids': sorted(union), 'distinct_nodes': 177, 'source_pins': pins,
    'recommended_native_argv': ['tests/unit/risk/test_hardening_gates.py'],
    'scope': 'Newly recovered165 H3 cases plus12 newD17 cases; no prior755/KR6/propertycohort. Includes35originalvalidreduction/inversecases. AMD8otherfiles mappedsourceonly, noinventednewpasscredit.',
    'windows_authority': union}
(EV / 'native-selection.json').write_text(json.dumps(selection, indent=2) + '\n', encoding='utf-8')
(EV / 'final-production.patch').write_text(''.join(patch), encoding='utf-8')
receipt = {
    'status': 'H3_SOURCE_FROZEN_WINDOWS_CAUSAL_UNION177_GREEN_SEVEN_REVERSE_CONTROLS_KILLED_NATIVE_REVIEW_PENDING',
    'created_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'owned_paths_sha256': pins,
    'source_function_changes': changed,
    'all_other_function_asts_unchanged': unchanged,
    'whole_module_ast_outside_allowed_functions_import_and_constant_unchanged': True,
    'unrelated_production_paths_changed': [],
    'original_saved_test': {'path': str(original_test), 'bytes': 53479, 'sha256': sha(original_test)},
    'original_test_contracts': {'all26originaltestbodiesandassertionspreserved': True,
        'only2bodyadditions': 'Directnativeevaluate_gatesrawrefusalassertions before end-to-enddecide+verify', 'new_test': new_test, 'new_cases': 12},
    'baseline_original': {'receipt': 'baseline-windows-r1/receipt.json', 'counts': read('baseline-windows-r1')['counts'], 'module_origins': 97, 'source_unchanged': True},
    'full_original_postfix': {'receipt': 'final-h3-windows/receipt.json', 'counts': full['counts'], 'scope': 'Actual165PASS afteroriginal3gaps; laterD17reuse justifiedbelow, notsingle177finalWindowsrun.'},
    'd17_regression': {'before_forward6': read('d17-before-windows')['counts'],
        'before_both_sides12': read('d17-both-sides-before-cache')['counts'], 'after_both_sides12': d17['counts'],
        'literal_fraction_oracle': 'EQUITY/COMMODITYmislabeledCRYPTO: at±3599999msand±3600000ms quantity1/2,risk1/20000; at±3600001ms quantity1,risk1/10000. Explicitzero-fee100USDrequestat100/stop99/equity10000.',
        'independent_verifier': 'Farqty1approvalresealedontoNearfactsMUSTrefuse; verifier-onlybrakereversalactuallykilled.',
        'native_kernel_unchanged': 'risk_sizing.session_multiplier untouched; evaluatorusesactualscheduledfamily; verifierindependentpredicate.'},
    'causal_windows_union': {'distinct_pass': 177, 'retained_original_pass': 154, 'rechecked_strengthened_original': 11, 'new_D17': 12, 'errors': 0, 'skips': 0,
        'reuse_reason': 'COIN/INDEX/non-schedulednativefamilyargumentunchanged; trueTRADIFIargumentunchanged; inconsistent-familyhealthyonesegmenthasnotransitionsandfactor1. Reductionsreturnbeforeentrybrake. Only2oldtestbodiesstrengthenedand11actualcasesrecheckedoncurrentproductbytes.',
        'excluded': 'Old6forwardD17parameterizationreplacedby12; mutant/repaired/restoredrechecksarenotnewcredit.'},
    'reverse_controls': {'earlier_survivor': 'mutations/H3-held-spec-L0/run/receipt.json actual1PASS; end-to-endpost-verifiermaskedrawL0fault. Savedhonestly, directrawassertionsstrengthened.',
        'final_receipt': 'mutations/campaign-r2/result.json', 'status': mutation['status'], 'baseline_cases': 4, 'actual_assertion_failures': 7, 'restored_cases': 4,
        'active_worktree_unchanged': True, 'execution_copy_fully_restored': True, 'H4_claim': False},
    'static': {'ruff': 'ruff-frozen-r2/receipt.json', 'format': 'format-check-frozen-r2/receipt.json', 'strict_mypy': 'mypy-frozen-r2/receipt.json', 'all3passonfinalpins': True},
    'AMD8': 'Existingtest_guard_selection337/451/561+test_ceilings567sourcecontrols mappedinsaved-partial-inventory; notrerun/creditedasnewpasses. H3doesnotmodifyguardselection/ceilings/livefactreads. No concreteadditionalcallorderconcern;35inverseH3casesincludedinnative177.',
    'pending': ['IndependentpeerD17finaldiffclosure', 'ParentGit/HANDOFF/archive/nativeH3once', 'Task/wholephaseacceptanceandH4/Vgates'],
}
for job in ['ruff-frozen-r2', 'format-check-frozen-r2', 'mypy-frozen-r2']:
    check = read(job)
    assert check['returncode'] == 0 and check['after'] == pins
inputs = ['saved-partial-inventory.json', 'selective-port.json', 'final-h3-windows/receipt.json', 'd17-after-and-direct-windows/receipt.json', 'd17-both-sides-before-cache/receipt.json', 'd17-both-sides-after-windows/receipt.json', 'mutations/campaign-r2/result.json', 'native-selection.json', 'final-production.patch']
receipt['input_sha256'] = {rel: sha(EV / rel) for rel in inputs}
(EV / 'final-verification.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'sha256': sha(EV / 'final-verification.json'),
                  'selection_sha256': sha(EV / 'native-selection.json'), 'union': 177,
                  'source_pins': pins, 'changed_functions': changed, 'unchanged_functions': unchanged}))
