"""Independent completed RED guard audit. GREEN v19 is retained unexecuted."""
from pathlib import Path
from collections import Counter
import argparse
import ast
import hashlib
import json
import re
import runpy

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'minimum-feasibility-v1'
CONFIG = HERE.parent / 'native-configured-binding-v1'
RUN = ROOT / '.cache/linux-gate/R11-GUARD-BINDING/run-0001'
PRIOR = ROOT / '.cache/linux-gate/R11-CONFIGURED-BINDING/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
digest = lambda b: hashlib.sha256(b).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--freeze-sha256', required=True)
    parser.add_argument('--observation-sha256', required=True)
    args = parser.parse_args()
    output = HERE / 'whole-independent-completed-red-audit-01a16039-v20.json'
    assert not output.exists()
    utilities_path = OLD / 'audit_combined_full_01a16039.py'
    assert sha(utilities_path) == '58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814'
    # This is the prior stdlib AUDIT utility, not product/test source. Its guarded
    # main is not executed. Raw failure parser was independently checked on16
    # accepted full failures and used for the closed previous whole audit.
    utilities = runpy.run_path(str(utilities_path), run_name='prior_audit_utilities')
    git, rows, count_cases, raw_failure, utc_ns = [utilities[n] for n in ('git', 'rows', 'count_cases', 'raw_failure', 'utc_ns')]
    observer_path = HERE / 'observe_whole_guard_freeze_v18.py'
    assert sha(observer_path) == 'd842f5b4c3f1929618dd590eb8e87e8a398bac7993f0f45069bdcbd2709de07f'
    observer = runpy.run_path(str(observer_path), run_name='whole_metadata_utilities')
    inventory = observer['inventory']
    freeze_path, observation_path = HERE / 'whole-before-01a16039.json', HERE / 'whole-independent-preterminal-source-observation-v1.json'
    assert sha(freeze_path) == args.freeze_sha256 and sha(observation_path) == args.observation_sha256
    freeze, observation = json.loads(freeze_path.read_text()), json.loads(observation_path.read_text())
    host_path = HERE / 'whole-host-01a16039-receipt.json'
    host = json.loads(host_path.read_text())
    assert host['exit'] == 1  # A completed actual host receipt is mandatory.
    pins = freeze['pins']
    extra = freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert len(pins) == 969 and set(extra) == {'.claude/settings.local.json'}
    assert freeze['expected_snapshot_regular_files'] == 970 and freeze['expected_passes_per_leg'] == 24165
    paths = set(filter(None, git('ls-files', '-z').decode().split('\0')))
    before = {p: sha(ROOT / p) for p in pins}
    memory_before = {p: sha(Path(p)) for p in freeze['shared_memory_pins']}
    assert paths == set(pins) and before == pins and memory_before == freeze['shared_memory_pins']
    assert inventory() == paths | set(extra) and all(sha(ROOT / p) == value for p, value in extra.items())
    head, origin = [git('rev-parse', revision).decode().strip() for revision in ('HEAD', 'origin/main')]
    assert head == origin == freeze['head'] and git('status', '--porcelain').decode().strip() == ''
    assert observation['freeze_sha256'] == sha(freeze_path) and observation['head'] == observation['origin'] == head
    assert observation['source969_same_existing_memory2_exact_now'] and observation['snapshot_inventory970_exact_now']
    assert observation['host_driver_sha256'] == sha(HERE / 'run_whole_gate_01a16039.py') == '4af9a329fc4d79aea7c24a72918dfc1831f2bf0982a58c017f8d266155e9289d'
    assert freeze_path.stat().st_mtime_ns == observation['freeze_mtime_ns']
    assert host['freeze_sha256'] == sha(freeze_path) and host['all969_tracked_bytes_unchanged'] and host['same_existing_memory2_unchanged'] and host['head_origin_status_unchanged'] and host['known_ignored_app_setting_hash_only_and_complete_snapshot_inventory_stable']
    assert host['command'] == ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'gate', '--label', 'R11-GUARD-BINDING']
    bundle_path = HERE / 'candidate-bundle-v18-pinned.json'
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
    expected_changed = ['docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'src/trader/admin/ctl/virtual_account.py', 'src/trader/risk/memory_store.py', 'src/trader/risk/paper_guard.py', 'tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_stage_a_wiring.py']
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
    assert set(focus_freeze['pins']) == set(pins) and focus_delta == ['docs/HANDOFF.md', 'docs/spec/readme-answers.md']
    summary = json.loads((RUN / 'summary.json').read_text())
    assert summary['label'] == 'R11-GUARD-BINDING' and summary['run'] == 'run-0001' and summary['head'] == head
    prior_summary = json.loads((PRIOR / 'summary.json').read_text())
    assert summary['image'] == prior_summary['image'] and summary['image']['id'] == freeze['image'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    assert summary['locks'] == prior_summary['locks'] == {p: pins[p] for p in summary['locks']}
    ledger_path = ROOT / 'scripts/linux_ledger.json'
    ledger_bytes, ledger = ledger_path.read_bytes(), json.loads(ledger_path.read_text())
    assert digest(ledger_bytes) == pins['scripts/linux_ledger.json'] == previous_pins['scripts/linux_ledger.json'] == summary['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
    assert summary['baseline_sha256'] == prior_summary['baseline_sha256'] and pins['scripts/linux_gate.py'] == previous_pins['scripts/linux_gate.py']
    assert ledger_bytes.replace(b'\r\n', b'\n') == git('show', head + ':scripts/linux_ledger.json')
    assert set(summary['containers']) == {'tools', 'pytest-A', 'pytest-B'}
    install = '===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work'
    raw_pins, texts, reports, chronology = {}, {}, {}, {}
    findings = []
    def need(condition, message, detail=None):
        if not condition:
            findings.append({'check': message, 'detail': detail})
    for name in ('tools', 'pytest-A', 'pytest-B'):
        path = RUN / (name + '.log')
        text = texts[name] = path.read_text(encoding='utf-8')
        raw_pins[path.name] = sha(path)
        markers = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in text.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
        assert len(markers) == 1, 'Terminal sole raw result required:' + name
        report = reports[name] = markers[0]
        container = summary['containers'][name]
        assert report['python'] == container['python'] == '3.14.8' and report['machine'] == container['machine'] == 'x86_64'
        assert report['started_utc'] == container['started_utc'] and report['max_rss_kib'] == container['max_rss_kib']
        assert {n: r['seconds'] for n, r in report['steps'].items()} == container['durations']
        assert report['steps']['snapshot']['exit'] == report['steps']['install']['exit'] == 0
        assert report['steps']['snapshot']['files'] == 970 and report['steps']['snapshot']['skipped'] == 0
        assert [line for line in text.splitlines() if line.startswith('===== install:')] == [install]
        chronology[name] = utc_ns(report['started_utc']) - observation['freeze_mtime_ns']
        assert chronology[name] > 0
    tools = reports['tools']['steps']
    assert set(tools) == {'snapshot', 'install', 'ruff-check', 'ruff-format', 'mypy', 'lint-imports', 'lock-verify'}
    need(all(r['exit'] == 0 for n, r in tools.items() if n != 'mypy'), 'all ordinary non-mypy whole static tools pass')
    assert [line for line in texts['tools'].splitlines() if line.startswith('===== ') and line not in {'===== snapshot', install}] == ['===== ruff-check: ruff check .', '===== ruff-format: ruff format --check .', '===== mypy: mypy --strict', '===== lint-imports: lint-imports --cache-dir .cache/import-linter-linux', '===== lock-verify: python -I scripts/lock.py verify']
    expected_mypy = Counter({(r['file'], r['code'], r['message']): r['count'] for r in ledger['mypy']})
    actual_mypy = Counter()
    for error in tools['mypy']['errors']:
        matches = [k for k in expected_mypy if error['file'] == k[0] and error['code'] == k[1] and error['message'].startswith(k[2])]
        need(len(matches) == 1, 'unique known mypy diagnostic', error)
        if len(matches) == 1:
            actual_mypy[matches[0]] += 1
    need(tools['mypy']['exit'] == 1 and actual_mypy == expected_mypy and sum(actual_mypy.values()) == 6, 'exact6 original mypy diagnostics')
    pattern = re.compile(r'^(.+?):(\d+): error: (.+)  \[([^\]]+)\]$')
    raw_mypy = Counter((m[1], int(m[2]), m[4], m[3]) for line in texts['tools'].splitlines() if (m := pattern.fullmatch(line)))
    assert raw_mypy == Counter((r['file'], r['line'], r['code'], r['message']) for r in tools['mypy']['errors'])
    skips = {r['reason']: r['ceiling'] for r in ledger['skips']}
    assert sum(skips.values()) == 115
    per_leg, all_failures = {}, []
    extra_id = 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src'
    extra_fingerprint = '56d5a5efa987efd779d40847a4de4611ee135627994fb70aa2f2cc09677390a6'
    extra_key = (extra_id, 'failed')
    expected_counts = {'collect': 3, 'failed': 6, 'passed': 24164, 'skipped': 115}
    source_text = (ROOT / 'src/trader/risk/paper_guard.py').read_text(encoding='utf-8')
    source_tree = ast.parse(source_text)
    offending = [node for node in source_tree.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == '_BIND_GUARD_COMMIT_OPERATIONS']
    assert len(offending) == 1 and offending[0].lineno == 2461
    statement = ast.get_source_segment(source_text, offending[0])
    assert statement == '_BIND_GUARD_COMMIT_OPERATIONS(\n    PaperGuardOwner,\n    vars(PaperGuardOwner)["_check_guard_model"],\n    vars(PaperGuardOwner)["_guard_current"],\n)'
    tripwire = ast.parse((ROOT / 'tests/architecture/test_tripwires.py').read_text(encoding='utf-8'))
    tripwire_function = next(node for node in tripwire.body if isinstance(node, ast.FunctionDef) and node.name == extra_id.split('::')[1])
    assert ast.unparse(tripwire_function.body[0]) == 'assert _render(scan_files(scan_import_time_state, SRC_CODE)) == []'
    extra_observed = []
    for leg in ('A', 'B'):
        name = 'pytest-' + leg
        assert set(reports[name]['steps']) == {'snapshot', 'install', name}
        step, report = reports[name]['steps'][name], reports[name]['steps'][name]['report']
        command = f'===== {name}: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-{name}.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q'
        assert [line for line in texts[name].splitlines() if line.startswith('===== ' + name + ':')] == [command]
        need(step['exit'] == report['exit_status'] == 1 and report['outcomes'] == summary['counts'][name] == expected_counts, 'RED actual24164 plus six failed/three collect/115 skips:' + name, report['outcomes'])
        need(report['deselected'] == 0 and report['skips'] == skips, 'zero deselect/exact115 skip reasons:' + name)
        expected_failures = {(r['id'], r['kind']): r['fingerprint'] for r in ledger['pytest'] if r['leg'] == leg}
        actual = {(r['id'], r['kind']): r['fingerprint'] for r in report['failures']}
        assert extra_key not in expected_failures
        need(len(report['failures']) == len(actual) == 9 and {k: v for k, v in actual.items() if k != extra_key} == expected_failures and actual.get(extra_key) == extra_fingerprint, 'all8 original failure IDs/fingerprints exact plus sole HYG-1 additional failure:' + name)
        extra_observed.append({'id': extra_id, 'kind': 'failed', 'leg': leg, 'owner': 'UNOWNED', 'reason': '', 'fingerprint': extra_fingerprint})
        assert texts[name].count("E       AssertionError: assert ['src/trader/risk/paper_guard.py:2461 [HYG-1] statement runs at import'] == []") == 1
        reconstructed = []
        for failure in report['failures']:
            full = raw_failure(texts[name], failure)
            fingerprint = digest('\n'.join(full).encode('utf-8', errors='backslashreplace'))
            assert fingerprint == failure['fingerprint'] and [line[:400] for line in full[:80]] == failure['lines']
            reconstructed.append({'id': failure['id'], 'kind': failure['kind'], 'fingerprint': fingerprint, 'full_E_lines': full})
            all_failures.append({**failure, 'leg': leg})
        need('6 failed, 24164 passed, 115 skipped, 3 errors' in texts[name] and '115 skipped' in texts[name] and '3 errors' in texts[name], 'raw terminal exact RED totals:' + name)
        need(not any(r['id'].split('::')[0] in cases for r in report['failures']), 'new/retained five module cases not concealed by failure:' + name)
        per_leg[leg] = {'outcomes': report['outcomes'], 'skips': report['skips'], 'deselected': report['deselected'], 'command': command, 'full_raw_failure_reconstructions': reconstructed}
    observed = json.loads((RUN / 'observed-ledger.json').read_text())
    failures = json.loads((RUN / 'failures.json').read_text())
    for doc in (observed, failures):
        assert doc['head'] == head and doc['label'] == freeze['label'] and doc['run'] == 'run-0001'
    for name, keys in (('pytest', ('id', 'kind', 'leg')), ('mypy', ('file', 'code', 'message')), ('skips', ('reason',))):
        expected_rows = ledger[name] + extra_observed if name == 'pytest' else ledger[name]
        need(rows(observed[name], keys) == rows(expected_rows, keys), 'complete observed ledger exact with sole declared HYG-1 extra:' + name)
    assert rows(failures['failures'], ('id', 'kind', 'leg')) == rows(all_failures, ('id', 'kind', 'leg'))
    for p in ('summary.json', 'observed-ledger.json', 'failures.json'):
        raw_pins[p] = sha(RUN / p)
    # No pure domain/preview serializer changed since accepted configured whole.
    assert all(pins[p] == value for p, value in previous_pins.items() if p.startswith('src/trader_domain/'))
    assert pins['src/trader/risk/engine.py'] == previous_pins['src/trader/risk/engine.py']
    compatibility_path = OLD / 'original-compat-after-minimum-linux-run0001.json'
    assert sha(compatibility_path) == 'b8ee5b5e6f376d6f91219f4ba9492d40d4d7985239df7566f9b6deb09840cde3'
    assert sha(OLD / 'compat-root-audit-run0001.json') == '75231e50f489b0a0aa318970a6eaf18dc6cc3232389fdafa6a48622c1373b932'
    compatibility_root = json.loads((OLD / 'compat-root-audit-run0001.json').read_text())
    assert all(sha(ROOT / '.cache/linux-gate/R11-MINIMUM-COMPAT/run-0001' / p) == value for p, value in compatibility_root['raw_pins'].items())
    manifest_dir = HERE.parent / 'fee-model-v1/original-compat-b9cfb943'
    assert sha(manifest_dir / 'manifest.json') == '43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a'
    manifest = json.loads((manifest_dir / 'manifest.json').read_text())
    assert len(manifest['files']) == 68 and len(manifest['contexts']) == 8
    assert all(sha(manifest_dir / p) == r['sha256'] and (manifest_dir / p).stat().st_size == r['bytes'] for p, r in manifest['files'].items())
    after = {p: sha(ROOT / p) for p in pins}
    memory_after = {p: sha(Path(p)) for p in memory_before}
    assert before == after == pins and memory_before == memory_after == freeze['shared_memory_pins']
    assert inventory() == set(pins) | set(extra) and all(sha(ROOT / p) == value for p, value in extra.items())
    assert git('rev-parse', 'HEAD').decode().strip() == git('rev-parse', 'origin/main').decode().strip() == head and not git('status', '--porcelain').decode().strip()
    assert sha(freeze_path) == args.freeze_sha256 and freeze_path.stat().st_mtime_ns == observation['freeze_mtime_ns']
    expected_gate_findings = [f'new pytest failed in leg {leg}: {extra_id}' for leg in ('A', 'B')]
    assert summary['verdict'] == 'RED' and summary['findings'] == expected_gate_findings
    assert not findings, findings
    acceptance = False
    result = {'schema': 'same-r11-native-guard-binding-independent-whole-completed-RED-audit-v20', 'reviewer': '/root/r11_feasibility', 'run': str(RUN), 'head_origin': head, 'source969_same_existing_memory2_exact_before_after': True, 'complete_snapshot_inventory970_exact_before_after': True, 'ignored_extra_file_hash_only_no_config_content': extra, 'privacy_boundary': 'Ignored app-setting bytes hashed only; contents never inspected/displayed/copied/mirrored by this audit. Metadata inventory must be exact, never silently incomplete.', 'freeze_sha256': sha(freeze_path), 'observation_sha256': sha(observation_path), 'host_receipt_sha256': sha(host_path), 'actual7_bundle_sha256': sha(bundle_path), 'prior_full24109_audit_sha256': sha(prior_audit_path), 'prior_full_to_current_changed_paths': changed, 'added_paths': sorted(added), 'actual_focused211_audit_sha256': sha(actual_audit_path), 'focused_to_whole_changed_paths': focus_delta, 'actual_five_module_AST_counts_and_exemptions': cases, 'original_passing_expectation_retained': '24109 + exactly newguard56 =24165 each whole leg', 'actual_totals': expected_counts, 'sole_additional_failure': {'id': extra_id, 'kind': 'failed', 'fingerprint': extra_fingerprint, 'source': 'src/trader/risk/paper_guard.py', 'line': 2461, 'statement': statement, 'rule': 'HYG-1 statement runs at import; not HYG-2 mutable global'}, 'prepared_green_v19_sha256_retained_unexecuted': sha(HERE / 'audit_whole_guard_binding_v19.py'), 'auditor_sha256': sha(Path(__file__)), 'raw_pins': raw_pins, 'pytest': per_leg, 'tools': tools, 'ledger_sha256': digest(ledger_bytes), 'ledger_waiver_or_skip_or_limit_change': False, 'software_pre_snapshot_UTC_minus_independent_freeze_mtime_ns': chronology, 'chronology_boundary': 'Same-host software UTC versus independent freeze mtime only; no independent Dockerdaemon/process-barrier telemetry claimed.', 'original68_baseline_and_completed_raw_receipts_retained_no_rerun': True, 'gate_verdict': summary['verdict'], 'gate_findings': summary['findings'], 'audit_findings': findings, 'evidence_consistent': not findings, 'acceptance_eligible': acceptance, 'scope': 'Only original native guard policy custody component on these committed bytes, following accepted configured risk/fee custody. FullRiskGate/evaluate/recheck/69/18P/native ENTRY/nonflat account/durable lifecycle/vault/mail/economic/fullR11 acceptance remains incomplete.'}
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'receipt': str(output), 'sha256': sha(output), 'gate_verdict': summary['verdict'], 'acceptance_eligible': acceptance, 'audit_findings': findings, 'source969_same2_inventory970_exact': True}))


if __name__ == '__main__':
    main()
