"""Offline proposal only: reuse sealed native peer proofs, never imports project modules."""
from pathlib import Path
import ast
import hashlib
import json

BASE = Path('C:/Users/NSDAA/CRYPTO')
H4 = BASE / '.cache/continuation-20261024/h4-execution'
OUT = H4 / 'acceptance-proposals/mv01-16'
SOURCE = BASE / '.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY/source'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())


def complete_key(row):
    targets = row.get('targets') or [{'path': row['path'], 'mutant_sha256': row['mutant_sha256']}]
    return tuple(sorted((item['path'].replace('\\', '/'), item['mutant_sha256']) for item in targets))


parent = H4 / 'acceptance/first956.json'
record = read(parent)
assert record['total_accepted'] == record['unique_complete_target_edits'] == len(record['kill_table']) == 956
seen = {complete_key(row): row['id'] for row in record['kill_table']}
assert len(seen) == 956
assert not record['H4_full_acceptance'] and not record['phase_acceptance']
pins = {str(parent.relative_to(BASE)): sha(parent)}
rows, packs = [], []
semantic_ids = {'H4-MV1-M1-1', 'H4-MV1-M1-4'}
late_import_ids = {'H4-MV0-M0-5', 'H4-MV0-M0-6'}
for folder, label, expected_peer in (
    ('mv01-12-cef', 'MV01-12-CEF', '8a4e32b32788a632452707adf675cd09393aa5e7fca974e426c4a50e396954fa'),
    ('mv0-m08-four-spellings-cef', 'MV0-M08-FOUR-SPELLINGS-CEF', 'bb66d0560920cb54b97bf0ae5dca6364ef503ba0717036788c0376e21d1d3f58'),
):
    peer_path = H4 / 'packs' / folder / 'handoff-runtime-review.json'
    assert sha(peer_path) == expected_peer
    peer = read(peer_path)
    assert peer['issues'] == []
    for name, digest in peer['raw_sha256'].items():
        path = BASE / name
        assert sha(path) == digest, name
        pins[str(path.relative_to(BASE))] = digest
    catalogue_path = H4 / 'packs' / folder / 'catalogue.json'
    catalogue = read(catalogue_path)
    catalogue_rows = {row['id']: row for row in catalogue['mutations']}
    run = H4 / 'runs' / label
    result = read(run / 'results.json')
    launcher_path = H4 / 'launchers' / (label + '-result.json')
    launcher = read(launcher_path)
    assert result['completed_selected_rows'] and result['source_unchanged'] and result['private_fully_restored']
    assert result['source_head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
    assert result['summary'] == ({'INFRA': 2, 'KILLED_CANDIDATE': 10} if label == 'MV01-12-CEF' else {'KILLED_CANDIDATE': 4})
    assert launcher['exit'] == (3 if label == 'MV01-12-CEF' else 0)
    assert all(row['status'] == 'BASELINE_PASS' for row in result['baselines'].values())
    causes = {row['id']: row for row in peer.get('named_primary_causes', [])}
    packs.append({'label': label, 'source_head': result['source_head'], 'peer_review_sha256': expected_peer, 'raw_summary': result['summary'], 'launcher_exit': launcher['exit'], 'baseline_groups': len(result['baselines']), 'physical_trials': len(result['results']), 'source_private_full_restore': True})
    for raw in result['results']:
        item = catalogue_rows[raw['id']]
        assert raw['mutant_sha256'] == item['candidate_mutant_sha256']
        assert raw['byte_exact_restored'] and raw['whole_private_inventory_restored']
        baseline = result['baselines'][raw['baseline']]
        restored = raw['restored_recheck']
        assert restored['status'] == 'BASELINE_PASS'
        assert baseline['proof']['collected_nodeids'] == raw['proof']['collected_nodeids'] == restored['proof']['collected_nodeids']
        for stage in (baseline, raw, restored):
            assert stage['junit']['errors'] == stage['junit']['skipped'] == 0
            assert not stage['proof']['integrity_errors']
            assert stage['proof']['platform'] == 'linux' and stage['proof']['version'] == '3.14.8'
            assert stage['proof']['profile'] == {'database_is_none': True, 'deadline_is_none': True, 'derandomize': True, 'max_examples': 500, 'name': 'gate'}
        failures = raw['proof']['failures']
        assert failures and all(failure['when'] == 'call' for failure in failures)
        assert raw['junit']['failures'] == len(failures)
        if raw['id'] in semantic_ids:
            assert raw['status'] == 'INFRA' and len(failures) == 1 and not failures[0]['actual_assertion']
        else:
            assert raw['status'] == 'KILLED_CANDIDATE' and all(failure['actual_assertion'] for failure in failures)
        signatures = [{'nodeid': failure['nodeid'], 'exception_type': failure['exception_type'], 'when': failure['when'], 'message_sha256': hashlib.sha256(failure['message'].encode()).hexdigest(), 'longrepr_sha256': hashlib.sha256(failure['longrepr'].encode()).hexdigest(), 'actual_assertion': failure['actual_assertion']} for failure in failures]
        entry = {
            'id': raw['id'], 'origin': item['origin'], 'description': item['description'],
            'path': raw['path'], 'base_sha256': raw['base_sha256'], 'mutant_sha256': raw['mutant_sha256'],
            'targets': [{'path': raw['path'], 'base_sha256': raw['base_sha256'], 'mutant_sha256': raw['mutant_sha256'], 'base_absent': raw.get('base_absent', False)}],
            'primary_nodes': raw['primary_nodes'], 'original_tests': item.get('original_tests', item['tests']),
            'raw_status': raw['status'], 'proposed_status': 'PROPOSED_CAUSAL_H4_KILL_NOT_ACCEPTED',
            'native_log': str(run / raw['log']), 'native_log_sha256': sha(run / raw['log']),
            'peer_review_sha256': expected_peer, 'native_profile': raw['proof']['profile'],
            'baseline_pid': baseline['pid'], 'mutant_pid': raw['pid'], 'restored_pid': restored['pid'],
            'same_collection': True, 'baseline_and_restored_green': True, 'byte_exact_full_restore': True,
            'failures': signatures,
            'causal_summary': causes[raw['id']]['cause'] if raw['id'] in causes else 'Original scanner call AssertionError VEN-1 from actual native SRC_CODE including created scratch file; no scratch-module import claimed.',
            'native_target_kind': item['target_kind'], 'application': item['application'],
            'qualification_proposed': 'EXACT_VALID_FIXTURE_CALL_SEMANTIC_ROOT_REVIEW_REQUIRED' if raw['id'] in semantic_ids else 'STRICT_ACTUAL_NAMED_ASSERTION',
            'late_scope_import_qualification_required': raw['id'] in late_import_ids,
            'own20_new_credit': 0,
        }
        if raw.get('base_absent'):
            assert raw['base_absence_restored']
            entry['absence_restored'] = True
            entry['created_file_evidence'] = {'scan_collection': raw['proof']['source_scan_collection'], 'scan_after': raw['proof']['source_scan_after'], 'no_module_import_claim': True}
        key = complete_key(entry)
        entry['same_complete_payload_as'] = seen.get(key)
        entry['proposed_new_unique_credit'] = 0 if key in seen else 1
        seen.setdefault(key, entry['id'])
        if raw['id'] in semantic_ids:
            entry['actual_semantic_failure'] = failures[0]
            entry['native_actual_module'] = raw['proof']['module_origins']['trader_domain.risk_inputs']
            entry['baseline_actual_module'] = baseline['proof']['module_origins']['trader_domain.risk_inputs']
            entry['restored_actual_module'] = restored['proof']['module_origins']['trader_domain.risk_inputs']
        rows.append(entry)
    pins[str(peer_path.relative_to(BASE))] = expected_peer
    pins[str(catalogue_path.relative_to(BASE))] = sha(catalogue_path)
    pins[str(launcher_path.relative_to(BASE))] = sha(launcher_path)

overlay = H4 / 'packs/mv01-proposal/metadata-overlay-v2/actual-scope-import-proof.json'
assert sha(overlay) == 'b0979bb38495a73873681c8cb7bdb4db9e6560ab1bbf951ea18d59fc67981ccb'
proof = read(overlay)
assert not proof['native_configure_before_module_proof']
assert proof['native_final_loaded_module_and_before_after_file_hashes'] and not proof['raw_results_or_catalogue_changed']
assert {row['id'] for row in proof['rows']} == late_import_ids
for row in proof['rows']:
    for stage in row['stages']:
        assert stage['module_at_configure'] is None
        assert stage['module_at_session_finish']['sha256'] == stage['target_file_before_hash'] == stage['target_file_after_hash']
pins[str(overlay.relative_to(BASE))] = sha(overlay)
old_catalogue = H4 / 'packs/mv01-proposal/catalogue.json'
assert sha(old_catalogue) == 'bad3cf6b7ef016824e6b25ebc89cabfe9b8971b956b4f310d7daf2f72165ff88'
pins[str(old_catalogue.relative_to(BASE))] = sha(old_catalogue)
origins = {(row['origin']['task'], row['origin']['id'], row['origin']['row_index']) for row in rows}
assert len(rows) == 16 and len(origins) == 13
assert sum(row['proposed_new_unique_credit'] for row in rows) == 16
assert len(seen) == 972
assert {row['id'] for row in rows if row['raw_status'] == 'INFRA'} == semantic_ids
manual = {
    'H4-MV1-M1-1': {
        'valid_fixture': 'Original native named test constructs USD_M BTCUSDT, BYBIT_LINEAR BTCUSDT and OKX BTC-USDT-SWAP with native per-venue fee/market/bracket builders. Distinct InstrumentKeys legitimately share BTCUSDT text. Baseline/restored same named test GREEN.',
        'actual_API_regression': 'Mutation in RiskInputs._one_per_instrument_and_venue at source2051 changes spec.key to spec.symbol. Native RiskInputs constructor raises pydantic ValidationError(an instrument repeats) during test call; a valid coexistence input is rejected.',
        'source_trace_qualification': 'Actual native traceback shows test_venue_inputs.py96 -> input_support.py548 RiskInputs constructor -> wrapped pydantic error. It does NOT expose the inner _distinct frame; mapping to exact edited2051/_distinct370-375 comes from sealed source/application and actual mutated-module origins, not an invented trace.',
        'not_claimed': 'No later equality/hash assertion completion or unsafe-trade approval alleged.'},
    'H4-MV1-M1-4': {
        'valid_fixture': 'Original native named negative removes only OKX entry from _SEGMENT_RULES with monkeypatch, then make_okx_spec. Declared API must refuse with ValidationError matching no instrument rule, never raw lookup KeyError. Baseline/restored GREEN.',
        'actual_API_regression': 'Mutation InstrumentRiskSpec._segment_problems replaces get+explicitmissingrule with direct subscript. Native trace test_venue_inputs.py269 -> input_support.py229 -> risk_inputs.py551 _consistent -> mutated559 _SEGMENT_RULES[self.venue] -> KeyError(OKX_SWAP).',
        'not_claimed': 'No import/setup/collection fault, no generic KeyError whitelist, no later segment_families/synthetic/Bybit assertions completed after the exception.'},
}
for path in ('tests/unit/risk/test_venue_inputs.py', 'tests/unit/risk/input_support.py', 'src/trader_domain/risk_inputs.py'):
    pins[str((SOURCE / path).relative_to(BASE))] = sha(SOURCE / path)
proposal = {
    'schema': 'h4-mv01-sixteen-append-proposal-v1', 'status': 'PROPOSAL_ONLY_ROOT_REVIEW_REQUIRED_FIRST956_UNCHANGED',
    'parent': str(parent.relative_to(BASE)), 'parent_sha256': sha(parent), 'parent_total': 956,
    'proposed_total_if_root_accepts_all': 972, 'proposed_new_unique_payloads': 16,
    'actual_physical_trials': 16, 'original_obligations': 13,
    'original_task_obligation_counts': {'MV0': 8, 'MV1': 5},
    'M0_8_four_spellings': 'Four distinct complete payloads, one original M0-8 obligation; retain original catalogue/rowindex lineage on all4. Not4originalobligations.',
    'manual_candidates': manual,
    'manual_required_failure_signatures': {row['id']: row['failures'] for row in rows if row['id'] in semantic_ids},
    'late_scope_import_ids': sorted(late_import_ids),
    'late_scope_import_proof': {'path': str(overlay.relative_to(BASE)), 'sha256': sha(overlay), 'qualification': 'Actual final sys.modules path/hash plus exact before/afterfile and original frozen test direct import, not configure-time preload. Original source_text metadata retained, cataloguebad3 unchanged. Root per-row qualification required; no rerun.'},
    'dedup': 'Complete normalized sorted (path,mutant_sha256) tuples for all parent956 including targets[] composites, then all16. Zero duplicates; no own20extra or changed metadata credit.',
    'rows': rows, 'packs': packs, 'pinned_inputs': pins,
    'root_approval_schema': {'schema': 'h4-root-mv01-sixteen-qualification-v1', 'proposal_sha256': 'SET_AFTER_READING_PROPOSAL', 'approved_payload_ids': sorted(row['id'] for row in rows), 'semantic_failure_signatures': {row['id']: row['failures'] for row in rows if row['id'] in semantic_ids}, 'late_scope_import_ids': sorted(late_import_ids), 'reviewed_exact_fixture_source_trace_and_late_import_proof': True, 'reviewer': 'root', 'phase_acceptance': False},
    'raw_status_or_driver_changes': False, 'tests_imports_mutants_Docker': 0,
    'acceptance_credit_granted_by_proposal': 0, 'H4_full_acceptance': False, 'phase_acceptance': False,
    'remaining_after_candidate': 'KR0 retained20, KR12 prerequisite14 and guard/kernel independence/currentrepairs plus remaining H4/V/ARM/thorough/scope/publicexit; no entirePhase4 closure inferred.',
}
path = OUT / 'acceptance-proposal.json'
assert not path.exists()
path.write_text(json.dumps(proposal, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
assert sha(parent) == proposal['parent_sha256']
print(json.dumps({'status': proposal['status'], 'sha256': sha(path), 'parent_sha256': proposal['parent_sha256'], 'proposed_total': 972, 'original_obligations': 13, 'raw_pins_verified': len(pins)}))
