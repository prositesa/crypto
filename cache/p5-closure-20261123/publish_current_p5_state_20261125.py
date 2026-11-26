from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
COORD = ROOT / '.cache/market-data-recorder-20261124'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('current_state_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('current_state_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert not g.git(ROOT, 'status', '--porcelain')
continuation_path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
continuation = json.loads(continuation_path.read_text())
assert continuation['p5_root_head'] == head and continuation['p5_current_diagnostics']['all_terminal']
code_head = continuation['p5_current_root_code_head']
union = json.loads((CANON / '.cache/integration/p5-continuity-20261124/observed-retirement-current-union-20261125/complete.json').read_text())
assert union['code_paths'] == 7
assert set(g.git(ROOT, 'diff', '--name-only', union['base'], union['head'], '--', '.', ':(exclude)docs/**').splitlines()) == set(union['source_equation'])
for source_path, source_ref in union['source_equation'].items():
    assert g.runner(['git', '-C', str(ROOT), 'show', union['head'] + ':' + source_path]).stdout == g.runner(['git', '-C', str(ROOT), 'show', source_ref + ':' + source_path]).stdout
import hashlib
verified_code_head = union['head']
additional_layers = ('p5_paper_local_operating_union', 'p5_paper_local_oracle_union', 'p5_brain_policy_fixture_union', 'p5_native_listing_startup_union', 'p5_B33_current_test_union', 'p5_positive_size_fixture_union', 'p5_B33_two_fixture_union', 'p5_IOC_recovery_union', 'p5_IOC_literal_oracle_union', 'p5_late_main_integration_union', 'p5_outbox_peer_union', 'p5_reopen_terminal_union', 'p5_audit_corruption_fixture_union', 'p5_E19_vertical_union', 'p5_E19_contract_fixture_union', 'p5_constructed_event_union', 'p5_E19_child_layout_union')
additional_layers += ('p5_E19_wire_fixture_union', 'p5_recovery_join_repair_union', 'p5_persistent_exchange_fixture_union', 'p5_persistent_exchange_layout_union', 'p5_native_cover_replay_union', 'p5_E19_query_ack_filled_union', 'p5_protection_schema_compilers_union')
additional_layers += ('p5_filled_observer_error_union', 'p5_original_E19_campaign_union', 'p5_cover_schema_reuse_union', 'p5_schema_key_lint_fix_union', 'p5_original_fixture_chronology_union', 'p5_actual_entry_cancel_union')
additional_layers += ('p5_campaign_first_error_union',)
additional_layers += ('p5_missing_depth_input_union',)
additional_layers += ('p5_cancel_record_market_absence_union', 'p5_cancel_report_handling_union', 'p5_cancel_write_error_custody_union', 'p5_cancel_narrowing_fix_union')
additional_layers += ('p5_frame_free_cancel_chronology_union',)
additional_layers += ('p5_cancel_primary_saved_join_union',)
additional_layers += ('p5_B15_actual_repairs_union',)
additional_layers += ('p5_B15_remaining_reporting_union', 'p5_B15_liquidity_oracle_pin_union')
additional_layers += ('p5_peer_schema_fixture_union',)
additional_layers += ('p5_verified_pair_digest_union',)
additional_layers += ('p5_manual_diagnostic_collection_union',)
additional_layers += ('p5_B32_three_oracle_union', 'p5_B32_H2_coherent_repair_union', 'p5_H2_default_collection_union')
additional_layers += ('p5_other_kind_boundary_union',)
additional_layers += ('p5_once_full_validation_union', 'p5_B22_two_oracles_union')
additional_layers += ('p5_real_canary_fixture_union', 'p5_B22_existing_service_union', 'p5_outcome_recording_deadline_union', 'p5_failure_classification_union')
additional_layers += ('p5_install_clock_recovery_union',)
for layer_key in ('p5_finite_observer_union', 'p5_three_concrete_repair_union', 'p5_causal_observer_union', 'p5_runtime_cause_repairs_union', 'p5_guard_codec_reservation_union', 'p5_detached_risk_event_union', 'p5_protection_job_scope_union', 'p5_setting_model_union', 'p5_dispatch_intake_union', 'p5_physical_observer_union', 'p5_query_capture_union', 'p5_checkpoint_own_full_union', 'p5_history_delivery_union', 'p5_query_evidence_replay_union', 'p5_delivery_lifecycle_test_union', 'p5_delivery_scope_fixture_union', 'p5_query_whole_observer_union', 'p5_query_semantic_money_union', 'p5_bare_delivery_observer_retirement_union', 'p5_functional_protection_collector_union', 'p5_publish_pair_union', 'p5_main_integration_union', 'p5_current_repair_union', 'p5_receiver_lifetime_setup_union', 'p5_three_contract_tests_union', 'p5_B55_three_lane_union', 'p5_store_invalidation_union'):
    layer = continuation.get(layer_key)
    if layer is None:
        continue
    assert layer['base'] == verified_code_head and layer['clean']
    assert set(g.git(ROOT, 'diff', '--name-only', layer['base'], layer['head'], '--', '.', ':(exclude)docs/**').splitlines()) == {row['path'] for row in layer['paths']}
    for row in layer['paths']:
        raw = g.runner(['git', '-C', str(ROOT), 'show', layer['head'] + ':' + row['path']]).stdout
        assert hashlib.sha256(raw).hexdigest() == row['sha256']
    verified_code_head = layer['head']
additional_layers += ('p5_H3_functional_fixture_union', 'p5_autostart_skip_oracle_union', 'p5_full_digest_clock_order_union', 'p5_paper_boundary_union')
additional_layers += ('p5_H3_keyed_write_union', 'p5_B26_E14_H3_type_clock_note_union', 'p5_E14_shallow_native_fixture_union')
additional_layers += ('p5_historical_target_reuse_union',)
additional_layers += ('p5_H3_fixture_disposal_union',)
additional_layers += ('p5_functional_protection_hold_union',)
additional_layers += ('p5_financial_own_output_parse_union',)
for layer_key in additional_layers:
    layer = continuation.get(layer_key)
    if layer is None:
        continue
    assert layer['base'] == verified_code_head and layer['clean']
    assert set(g.git(ROOT, 'diff', '--name-only', layer['base'], layer['head'], '--', '.', ':(exclude)docs/**').splitlines()) == {row['path'] for row in layer['paths']}
    for row in layer['paths']:
        raw = g.runner(['git', '-C', str(ROOT), 'show', layer['head'] + ':' + row['path']]).stdout
        assert hashlib.sha256(raw).hexdigest() == row['sha256']
    verified_code_head = layer['head']
assert code_head == verified_code_head
# Prevent a stale OPEN/HEAD label from publishing an unverified remaining-work list.
ledger = json.loads((ROOT / 'docs/evidence/phase-5/exit-evidence.json').read_text(encoding='utf-8'))
assert ledger['schema'] == 'phase-exit-evidence/v1' and ledger['product_head'] == code_head
assert len(ledger['rows']) == 18 and len({r['key'] for r in ledger['rows']}) == 18
for row in ledger['rows']:
    assert row['established'] and row['remaining'] and row['evidence_group'] in ledger['groups']
    assert row['status'] in {'GREEN_RETAINED_PROOF_JOIN_PENDING','ACTUAL_FAILURE','PROOF_UNRESOLVED','MISSING_IMPLEMENTATION','GREEN_RETAINED_FINAL_TRAIN_PENDING','REQUIRED_FINAL_GATE','FINALIZATION'}
for refs in ledger['groups'].values():
    for ref in refs:
        assert hashlib.sha256(Path(ref['path']).read_bytes()).hexdigest() == ref['sha256']
assert ledger['already_done_e2e']['default_full_path_passed'] is True
assert ledger['final_workflow']['x86_whole_count'] == 1
non_docs = g.git(ROOT, 'diff', '--name-only', code_head, head, '--', '.', ':(exclude)docs/**').splitlines()
if non_docs:
    assert non_docs == ['AGENTS.md']
    assert hashlib.sha256((ROOT / 'AGENTS.md').read_bytes()).hexdigest() == continuation['p5_phase_entry_rule']['sha256']
root_lines = (ROOT / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines(keepends=True)
checkpoint, = [row for row in (ROOT / 'docs/evidence/phase-5/report.md').read_text(encoding='utf-8').splitlines(keepends=True) if row.startswith('Current checkpoint (')]
prefixes = ('- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-', '- **P5-VERIFIED-SOURCE-UNION-', '- **P5-PR216-CURRENT-MAIN-DOC-UNION-', '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-', '- **P5-CAUSAL-QUERY-CHECKPOINT-PAIR-', '- **P5-OBSERVED-CAPTURE-REPAIR-', '- **P5 OWNER11 CURRENT DISPOSITION,', '- **Current P5 source:**', '| Phase5 full closure |', '| P5-FILL-PROTECTION-20261124 |', '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |', '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |', '| P5-NATIVE-INTAKE-CACHE-20261125 |', '| P5-B55-STATIC-CACHE-20261125 |', '| P5-B55-FINANCIAL-CACHE-20261125 |', '| P5-B55-DEFAULT-CACHE-20261125 |')
values = {}
prefixes += ('- **P5 BRAIN POLICY FIXTURE DECISION,',)
prefixes += ('- **P5 CURRENT MEASURED REPAIR DECISIONS,',)
prefixes += ('- **P5 IOC PLANNER REPAIR DECISION,',)
prefixes += ('- **P5 OUTBOX PURE DECODE DECISION,',)
prefixes += ('- **P5 E19 REAL CHILD CLAIM,', '- **P5 EXTERNAL BBO PEER DECISION,', '- **P5 IOC ACK/TERMINAL DECISION,', '- **P5 RECOVERY JOIN REPAIR CLAIM,', '- **P5 RECOVERY JOIN MEASURED DISPOSITION,', '- **P5 CONSTRUCTED EVENT REPLAY DECISION,')
prefixes += ('- **P5 B55 REAL SOURCE DECISIONS,', '- **P5 PRODUCER REPAIR DECISIONS,', '- **PAPER LOCAL OPERATING USER DECISION,', '| P5-INVALIDATION-PRODUCER-CACHE-20261125 |', '| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 |')
prefixes += ('| P5-H2-SHARED-DB-200-20261126 |', '- **P5 FIVE FINISHED SOURCE HUNKS RETURN TO P6,', '- **P5 MANUAL COST DIAGNOSTICS CLAIM,')
prefixes += ('| P5-H3-NATIVE-GATE-REUSE-20261126 |', '- **P5 ORIGINAL NATIVE HORIZON CODE CLAIM,', '- **P5 ONCE IN FULL TRANSITION VALIDATION DECISION,', '- **P5 CURRENT BOOTSTRAP RAW BUILD CLAIM,', '- **P5 B22 CURRENT FAILURE REUSE CLAIM,', '- **P5 B22 RELATED FIXTURE RETURN,')
prefixes += ('- **P5 REAL CANARY AT POSITIVE READ DECISION,', '- **P5 DURABLE OUTCOME RECORDING DEADLINE DECISION,', '- **P5 ALREADY DELIVERED SERVICE SOURCE REUSE,', '- **P5 RETURNED OUTCOME HUNKS ADOPTED,', '- **P5 ONE REMAINING NATIVE CLASSIFICATION ADOPTION,')
prefixes += ('- **P5 MINIMAL INSTALL REUSE AND REAL CLOCK RECOVERY,',)
prefixes += ('- **P5 PAPER FACTS VALIDATE ONCE DECISION,', '- **P5 PAPER BOUNDARY ADOPTED / H3 ACTUAL TERMINAL,', '- **P5 PAPER BOUNDARY ACTUAL CONTROLS,', '- **P5 ACTUAL A546 / NATIVE VERIFICATION / H3 ADMIN,', '- **P5-H3-NATIVE-KEYED-WRITE-CANARY-20261126 CLAIM / actual prerequisites,')
prefixes += ('- **P5 RESUME BOUNDED REPAIR CLAIM /', '- **P5 B26 TEST REPAIR /', '- **P5 HISTORICAL TARGET DECODE CLAIM AMENDMENT /', '- **P5 E14 STRICT PROJECTION FIRST FAILURE FIX /')
prefixes += ('- **P5 B26 CHANGED ORIGINAL CONTROLS ACTUAL GREEN /', '- **P5 HISTORICAL TARGET REUSE SOURCE2 ADOPTED /')
prefixes += ('- **P5 HISTORICAL CONTROLS ACTUAL / H3 FIXTURE DISPOSAL CONDITIONAL CLAIM,',)
prefixes += ('- **P5 H3 ACTUAL INTERNAL VAULT LINKS / FIXTURE DISPOSAL ADOPTED,',)
prefixes += ('- **P5 CURRENT NATIVE SETUP FIRST FAILURE / TWO DISJOINT NEXT CLAIMS,', '- **P5 FUNCTIONAL PROTECTION RECOVERY CONFIG ADOPTED / H3 ACTUAL GREEN,')
prefixes += ('- **P5 FINANCIAL OWN OUTPUT PARSE SOURCE2 ADOPTED /',)
prefixes += ('- **P5 CODEC ORIGINAL CONTROLS ACTUAL /',)
prefixes += ('- **P5 PAIRED AFTER ACTUAL /',)
prefixes += ('- **P5 PR213 ORDINARY CONTAINMENT JOIN /',)
prefixes += ('- **P5 PRIVATE CACHE MEASUREMENT PREPARATION GO /', '- **P5 ALL18 VERIFIED REMAINING /', '- **P5 PLAN FIELDS REUSE SOURCE CLAIM,')
for prefix in prefixes:
    matches = {row for row in root_lines if row.startswith(prefix)}
    assert len(matches) == 1, 'Conflicting HANDOFF evidence for ' + prefix
    values[prefix], = matches
assert not g.git(COORD, 'status', '--porcelain')
g.git(COORD, 'fetch', 'origin', 'main')
g.git(COORD, 'merge', '--ff-only', 'origin/main')
before = g.git(COORD, 'rev-parse', 'HEAD')
path = COORD / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = [row for row in raw.decode('utf-8').splitlines(keepends=True) if not row.startswith('| P5-CURRENT-A3-REPAIR-20261125 |')]
for prefix, value in values.items():
    indices = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    if indices:
        assert len({rows[i] for i in indices}) == 1, 'Conflicting main HANDOFF rows for ' + prefix
        for i in indices:
            rows[i] = value
    else:
        if prefix.startswith('|'):
            prior = '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |' if prefix.startswith('| P5-JOURNAL-') else '| P5-FILL-PROTECTION-20261124 |'
            anchor, = [i for i, row in enumerate(rows) if row.startswith(prior)]
            rows[anchor + 1:anchor + 1] = [value]
        else:
            anchor, = [i for i, row in enumerate(rows) if row.startswith('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-')]
            rows[anchor:anchor] = [value, '\n']
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
path = COORD / 'docs/evidence/phase-5/report.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
index, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (')]
rows[index] = checkpoint
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
files = ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md']
# Preserve other main history while publishing the current Phase5 exit dispositions.
root_report = (ROOT / 'docs/evidence/phase-5/report.md').read_text(encoding='utf-8')
target = COORD / 'docs/evidence/phase-5/report.md'
current_report = target.read_text(encoding='utf-8')
for item in ledger['rows']:
    prefix = '| `' + item['key'] + '` |'
    original, = [s for s in current_report.splitlines() if s.startswith(prefix)]
    actual, = [s for s in root_report.splitlines() if s.startswith(prefix)]
    current_report = current_report.replace(original, actual)
current_report = current_report.replace('None has run. Each is **OPEN**.', root_report.split('## 6. User acceptance checks (plan section 15, after V)\n\n',1)[1].split('\n\n',1)[0])
target.write_text(current_report,encoding='utf-8',newline='\n')
target = COORD / 'docs/evidence/phase-5/exit-evidence.json'
target.write_bytes((ROOT / 'docs/evidence/phase-5/exit-evidence.json').read_bytes())
files.append('docs/evidence/phase-5/exit-evidence.json')
for name in ('docs/spec/lessons.md','docs/spec/mistakes-ledger.md'):
    marker = '## Verify remaining work before every phase or resume (2026-11-26)'
    source_text = (ROOT / name).read_text(encoding='utf-8')
    section = marker + source_text.split(marker,1)[1].split('\n## ',1)[0]
    target = COORD / name
    current_text = target.read_text(encoding='utf-8')
    if marker not in current_text:
        target.write_text(current_text.rstrip()+'\n\n'+section.rstrip()+'\n',encoding='utf-8',newline='\n')
        files.append(name)
    else:
        assert section.rstrip() == (marker + current_text.split(marker,1)[1].split('\n## ',1)[0]).rstrip()
answers = (ROOT / 'docs/spec/readme-answers.md').read_text(encoding='utf-8')
for marker in ('## SYNC-LOCK-AUTO-CONTINUE-20261125', '## PAPER-LOCAL-OPERATING-EVIDENCE-20261125', '## P5-CLOSE-DEPLOY-TODAY-20261125', '## P5-REMAINING-BEFORE-ANY-PHASE-20261126'):
    if marker not in answers:
        continue
    section = marker + answers.split(marker, 1)[1].split('\n## ', 1)[0]
    target = COORD / 'docs/spec/readme-answers.md'
    prior = target.read_text(encoding='utf-8')
    if marker not in prior:
        target.write_text(prior.rstrip() + '\n\n' + section.rstrip() + '\n', encoding='utf-8', newline='\n')
        files.append('docs/spec/readme-answers.md')
    else:
        assert section.rstrip() == (marker + prior.split(marker, 1)[1].split('\n## ', 1)[0]).rstrip()
marker = '## PAPER local operating evidence (2026-11-25)'
source_rules = (ROOT / 'docs/spec/RULES-PRECEDENCE.md').read_text(encoding='utf-8')
section = marker + source_rules.split(marker, 1)[1].split('\n## ', 1)[0]
target = COORD / 'docs/spec/RULES-PRECEDENCE.md'
prior = target.read_text(encoding='utf-8')
if marker not in prior:
    target.write_text(prior.rstrip() + '\n\n' + section.rstrip() + '\n', encoding='utf-8', newline='\n')
    files.append('docs/spec/RULES-PRECEDENCE.md')
else:
    assert section.rstrip() == (marker + prior.split(marker, 1)[1].split('\n## ', 1)[0]).rstrip()
files = list(dict.fromkeys(files))
sync_row = '| P5-SYNC-AUTO-CONTINUE-20261125 |'
root_row = [row for row in root_lines if row.startswith(sync_row)]
if root_row:
    assert len(root_row) == 1
    target = COORD / 'docs/HANDOFF.md'
    current = target.read_text(encoding='utf-8').splitlines(keepends=True)
    matches = [i for i, row in enumerate(current) if row.startswith(sync_row)]
    if matches:
        index, = matches
        current[index] = root_row[0]
    else:
        index, = [i for i, row in enumerate(current) if row.startswith('| P5-FILL-PROTECTION-20261124 |')]
        current.insert(index + 1, root_row[0])
    target.write_text(''.join(current), encoding='utf-8', newline='\n')
else:
    target = COORD / 'docs/HANDOFF.md'
    current = target.read_text(encoding='utf-8').splitlines(keepends=True)
    target.write_text(''.join(row for row in current if not row.startswith(sync_row)), encoding='utf-8', newline='\n')
c.pipeline(COORD, 'docs: share current P5 evidence and automatic sync continuation', files, 'HEAD:main', g.runner, expected_head=before)
main = g.git(COORD, 'rev-parse', 'HEAD')
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text())
assert value['p5_root_head'] == head and value['p5_current_diagnostics']['all_terminal']
value.update(main_pointer_head=main, phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_source_reuse'].update(integrated_into_root_carrier=True, status='SEE_CURRENT_P5_SOURCE_AND_SOURCE_BOUND_RECEIPTS_NO_PHASE_ACCEPTANCE')
value['p5_carrier_pr'].update(head=head, draft=True, merged=False)
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
for name in ('integrate_verified_source_reuse_and_observer_20261125.py', 'apply_functional_submit_action_budget_20261125.py', 'publish_current_p5_state_20261125.py', 'configure_plan_verify_02f_runs.py', 'checked_configure_prepare.py', 'configure_source_error_fixture_e9bc.py', 'review_system_error_fixture_e9bc.py', 'pregate_combined_ca81_20261125.py', 'extract_source_reuse_after.py', 'integrate_observed_and_retirement_repairs.py', 'pregate_observed_retirement_42f4_20261125.py', 'configure_combined_controls_42f4_20261125.py', 'record_combined_static_42f4_20261125.py', 'record_combined_dispatch_42f4_20261125.py', 'adopt_finite_observers_20261125.py', 'pregate_current_p5_union.py', 'configure_finite_observer_runs_20261125.py', 'record_finite_static_and_claim_20261125.py', 'record_finite_terminal_20261125.py', 'adopt_three_concrete_repairs_20261125.py', 'configure_three_repair_runs_20261125.py', 'record_three_repair_static_20261125.py', 'record_three_repair_terminal_20261125.py', 'archive_native_busy.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
for name in ('adopt_causal_observers_20261125.py', 'configure_causal_observer_runs_20261125.py', 'record_causal_static_20261125.py', 'prepare_causal_observer_runs_20261125.py', 'record_causal_terminal_20261125.py', 'refresh_causal_board_20261125.py', 'extract_primary_stale_facts_20261125.py', 'summarize_causal_cpu_20261125.py', 'adopt_measured_runtime_causes_20261125.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'root_head':head, 'main_pointer':main, 'phase_acceptance':False}))
