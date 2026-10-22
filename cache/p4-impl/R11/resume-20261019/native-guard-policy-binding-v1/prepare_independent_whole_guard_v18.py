from pathlib import Path
import ast,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO')
here=root/'.cache/p4-impl/R11/resume-20261019/native-guard-policy-binding-v1'
prior=here.parent/'native-configured-binding-v1'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(prior/'audit_whole_configured_binding_v1.py')=='711bc35b9760db389f36825a2fabb9d4510645ccb56af3c9b1426280a40e8f80'
assert sha(here/'run_whole_gate_01a16039.py')=='4af9a329fc4d79aea7c24a72918dfc1831f2bf0982a58c017f8d266155e9289d'
a=(prior/'audit_whole_configured_binding_v1.py').read_text()
def change(old,new,n=1):
 global a
 assert a.count(old)==n,(old,a.count(old),n)
 a=a.replace(old,new)
change('Prepared independent full24109 audit. Execute only after root terminal signal.','Prepared independent full24165 guard audit. Execute only after root terminal signal.')
change("OLD = HERE.parent / 'minimum-feasibility-v1'", "OLD = HERE.parent / 'minimum-feasibility-v1'\nCONFIG = HERE.parent / 'native-configured-binding-v1'")
change("R11-CONFIGURED-BINDING/run-0001", "R11-GUARD-BINDING/run-0001")
change("R11-STAGEA-MINIMUM/run-0001", "R11-CONFIGURED-BINDING/run-0001")
change('audit_whole_configured_binding_v1', 'audit_whole_guard_binding_v18',0) if False else None
change("observer_path = HERE / 'observe_whole_freeze_v1.py'", "observer_path = HERE / 'observe_whole_guard_freeze_v18.py'\n    assert sha(observer_path) == OBSERVER_SHA256")
change('len(pins) == 968','len(pins) == 969')
change("freeze['expected_snapshot_regular_files'] == 969 and freeze['expected_passes_per_leg'] == 24109", "freeze['expected_snapshot_regular_files'] == 970 and freeze['expected_passes_per_leg'] == 24165")
change("observation['source968_same_existing_memory2_exact_now'] and observation['snapshot_inventory969_exact_now']", "observation['source969_same_existing_memory2_exact_now'] and observation['snapshot_inventory970_exact_now']")
change("assert observation['host_driver_sha256'] == sha(HERE / 'run_whole_gate_01a16039.py')", "assert observation['host_driver_sha256'] == sha(HERE / 'run_whole_gate_01a16039.py') == '4af9a329fc4d79aea7c24a72918dfc1831f2bf0982a58c017f8d266155e9289d'")
change("host['all968_tracked_bytes_unchanged']", "host['all969_tracked_bytes_unchanged']")
change("'gate', '--label', 'R11-CONFIGURED-BINDING'", "'gate', '--label', 'R11-GUARD-BINDING'")
start=a.index("    bundle_path = HERE / 'candidate-bundle-sourcev3-testv8-six.json'")
end=a.index("    summary = json.loads((RUN / 'summary.json').read_text())",start)
a=a[:start]+'''    bundle_path = HERE / 'candidate-bundle-v18-pinned.json'
    assert sha(bundle_path) == '4542605c6c5399f638c8f5d4dc8f15a47f9344a6dd24f45c8da039cee2299328' == freeze['guard_bundle_sha256']
    bundle = json.loads(bundle_path.read_text())
    assert len(bundle['paths']) == 7 and all(pins[p] == r['candidate_sha256'] == sha(Path(r['candidate'])) for p, r in bundle['paths'].items())
    prior_audit_path = CONFIG / 'whole-independent-completed-audit-01a16039-v1.json'
    prior_freeze_path = CONFIG / 'whole-before-01a16039.json'
    assert sha(prior_audit_path) == '373b157bb2908c6f5e2f54e48ac6b090208ddf377e4f958e9f6f6def7196718e'
    assert sha(prior_freeze_path) == 'b240fa1107de7394322b0c99ba37510782e28d0d0eb0fcceec42e57082002336'
    prior_audit, prior_freeze = json.loads(prior_audit_path.read_text()), json.loads(prior_freeze_path.read_text())
    assert prior_audit['acceptance_eligible'] and prior_audit['gate_verdict'] == 'GREEN' and not prior_audit['audit_findings']
    assert all(sha(PRIOR / p) == value for p, value in prior_audit['raw_pins'].items())
    previous_pins = prior_freeze['pins']
    added = set(pins) - set(previous_pins)
    assert added == {'tests/unit/ctl/test_native_guard_policy_binding.py'} and not set(previous_pins) - set(pins)
    changed = sorted(p for p in previous_pins if previous_pins[p] != pins[p])
    expected_changed = ['docs/HANDOFF.md', 'src/trader/admin/ctl/virtual_account.py', 'src/trader/risk/memory_store.py', 'src/trader/risk/paper_guard.py', 'tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_stage_a_wiring.py']
    assert changed == expected_changed
    case_expectations = {'tests/unit/ctl/test_native_guard_policy_binding.py':56, 'tests/unit/ctl/test_native_risk_policy_binding.py':38, 'tests/unit/ctl/test_paper_fee_wiring.py':28, 'tests/unit/ctl/test_native_risk_config_source.py':35, 'tests/unit/ctl/test_stage_a_wiring.py':47}
    cases = {p: count_cases(ROOT / p) for p in case_expectations}
    assert all(value == (case_expectations[p], []) for p, value in cases.items())
    assert sum(n for n, _exemptions in cases.values()) == 204 and bundle['new_case_count'] == 56 and 24109 + 56 == 24165
    actual_audit_path = HERE / 'actual211-independent-completed-audit-v18.json'
    actual_root_audit_path = HERE / 'actual211-root-completed-audit-v18.json'
    assert sha(actual_audit_path) == freeze['actual211_independent_audit_sha256']
    assert sha(actual_root_audit_path) == freeze['actual211_root_audit_sha256']
    actual_audit = json.loads(actual_audit_path.read_text())
    assert actual_audit['actual211_pass'] and not actual_audit['whole_gate_or_full_R11_acceptance']
    assert actual_audit['auditor_sha256'] == '69e345d4c43580041b9690403c8a2586c4c586e626754c73ec23577cb7692e5f'
    assert json.loads(actual_root_audit_path.read_text())['actual211_pass']
    focus_run = ROOT / '.cache/linux-gate/R11-GUARD-BINDING-ACTUAL211/run-0001'
    assert all(sha(focus_run / p) == value for p, value in actual_audit['raw_pins'].items())
    focus_freeze = json.loads((HERE / 'actual211-before-v18.json').read_text())
    assert actual_audit['source_freeze_sha256'] == sha(HERE / 'actual211-before-v18.json')
    focus_delta = sorted(p for p in pins if pins[p] != focus_freeze['pins'].get(p))
    assert set(focus_freeze['pins']) == set(pins) and focus_delta == ['docs/HANDOFF.md']
''' +a[end:]
change("summary['label'] == 'R11-CONFIGURED-BINDING'", "summary['label'] == 'R11-GUARD-BINDING'")
change("report['steps']['snapshot']['files'] == 969", "report['steps']['snapshot']['files'] == 970")
change("'passed': 24109", "'passed': 24165")
change("'full24109 plus exact known ledger totals:'", "'full24165 plus exact known ledger totals:'")
change("'24109 passed'", "'24165 passed'")
change("'new/retained four module cases not concealed by failure:'", "'new/retained five module cases not concealed by failure:'")
change('No pure domain/preview serializer changed since accepted minimum whole.','No pure domain/preview serializer changed since accepted configured whole.')
change("'same-r11-configured-native-binding-independent-whole-completed-audit-v1'", "'same-r11-native-guard-binding-independent-whole-completed-audit-v18'")
for x,y in [("'source968_same_existing_memory2_exact_before_after'","'source969_same_existing_memory2_exact_before_after'"),("'complete_snapshot_inventory969_exact_before_after'","'complete_snapshot_inventory970_exact_before_after'"),("'actual6_bundle_sha256'","'actual7_bundle_sha256'"),("'prior_full24071_audit_sha256'","'prior_full24109_audit_sha256'"),("'actual_focused148_audit_sha256'","'actual_focused211_audit_sha256'"),("'actual_four_module_AST_counts_and_exemptions'","'actual_five_module_AST_counts_and_exemptions'"),("'24071 + exactly new38 =24109 each whole leg'","'24109 + exactly newguard56 =24165 each whole leg'"),("'source968_same2_inventory969_exact'","'source969_same2_inventory970_exact'")]:
 change(x,y)
change('Only configured native risk/fee policy custody component on these committed bytes.','Only original native guard policy custody component on these committed bytes, following accepted configured risk/fee custody.')
# Independent metadata inventory/observation remains code-only and has a guarded main.
o=(prior/'observe_whole_freeze_v1.py').read_text()
o=o.replace('968','@@SRC@@').replace('969','970').replace('@@SRC@@','969').replace('configured-binding-whole','guard-binding-whole')
o=o.replace("assert len(pins) == 969", "assert sha(HERE / 'run_whole_gate_01a16039.py') == '4af9a329fc4d79aea7c24a72918dfc1831f2bf0982a58c017f8d266155e9289d'\n    assert len(pins) == 969")
observer=here/'observe_whole_guard_freeze_v18.py'
assert not observer.exists()
observer.write_text(o,encoding='utf-8',newline='\n')
a=a.replace('OBSERVER_SHA256',repr(sha(observer)))
ast.parse(a)
target=here/'audit_whole_guard_binding_v18.py'
assert not target.exists()
target.write_text(a,encoding='utf-8',newline='\n')
print(json.dumps({'auditor':str(target),'sha256':sha(target),'observer':str(observer),'observer_sha256':sha(observer),'executed':False,'source_writes':False}))
