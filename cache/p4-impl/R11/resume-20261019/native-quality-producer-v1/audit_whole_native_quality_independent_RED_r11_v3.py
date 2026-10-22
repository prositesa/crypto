"""Independent completed RED native-quality whole audit; no product execution."""
from pathlib import Path
from collections import Counter
import ast
import hashlib
import json
import re
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
GUARD=HERE.parent/'native-guard-policy-binding-v1'
OLD=HERE.parent/'minimum-feasibility-v1'
RUN=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY/run-0001'
PRIOR=ROOT/'.cache/linux-gate/R11-GUARD-BINDING/run-0002'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
digest=lambda b:hashlib.sha256(b).hexdigest()
load_json=lambda p:json.loads(p.read_text())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT)

def main():
    output=HERE/'whole-independent-completed-RED-audit-r11-v3.json'
    assert not output.exists()
    host_path=HERE/'whole-host-result.json'
    host=load_json(host_path)  # Mandatory terminal receipt before raw/summary access.
    assert host['exit']==1 and host['raw_audits_required_before_acceptance']
    assert sha(host_path)=='d19bdee5ee542c45281eecc93923846e0e278814a77bf70093574d02841bbe6e'
    freeze_path=HERE/'whole-before.json'
    assert sha(freeze_path)==host['freeze_sha256']=='6a648a6b5902348dedb68fdef774ca2e115e934d30f4995e7c377205091c3368'
    freeze=load_json(freeze_path)
    pins,head=freeze['pins'],freeze['head']
    assert len(pins)==971 and len(freeze['shared_memory_pins'])==2
    assert head=='64699be8a93ebf2b090de93055d6c87b86ef900b' and freeze['label']=='R11-NATIVE-QUALITY'
    assert freeze['expected_snapshot_regular_files']==972 and freeze['expected_passes_per_leg']==24245
    assert host['all971_same2_snapshot972_hashonly_head_status_exact']
    assert host['command']==['C:/Python314/python.exe','-I','scripts/linux_gate.py','gate','--label','R11-NATIVE-QUALITY']
    observation_path=HERE/'whole-independent-preterminal-observation-r11-v1.json'
    assert sha(observation_path)=='6441fd9fb088d8f49c2928e433e46fd73dcff1acb26ff475553fced5dde32b6c'
    observation=load_json(observation_path)
    assert observation['freeze_sha256']==sha(freeze_path) and observation['freeze_mtime_ns']==freeze_path.stat().st_mtime_ns
    assert observation['source971_SAME2_inventory972_hashonly_head_status_exact_now'] and not observation['partial_raw_summary_host_or_ignored_config_content_read']
    assert observation['host_driver_sha256']==sha(HERE/'run_whole_gate_root.py')
    observer=GUARD/'observe_whole_guard_freeze_v18.py'
    assert sha(observer)==observation['inventory_helper_sha256']=='d842f5b4c3f1929618dd590eb8e87e8a398bac7993f0f45069bdcbd2709de07f'
    inventory=runpy.run_path(str(observer),run_name='metadata_inventory_only')['inventory']
    extra=freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert set(extra)=={'.claude/settings.local.json'}
    def stable():
        assert all(sha(ROOT/p)==v for p,v in pins.items())
        assert all(sha(Path(p))==v for p,v in freeze['shared_memory_pins'].items())
        assert all(sha(ROOT/p)==v for p,v in extra.items())
        assert inventory()==set(pins)|set(extra)
        assert set(git('ls-files','-z').decode().split('\0'))-{''}==set(pins)
        assert git('rev-parse','HEAD').decode().strip()==git('rev-parse','origin/main').decode().strip()==head
        assert git('status','--porcelain').decode().strip()==''
    stable()
    utility=OLD/'audit_combined_full_01a16039.py'
    assert sha(utility)=='58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814'
    util=runpy.run_path(str(utility),run_name='raw_audit_utilities_only')
    rows,count_cases,raw_failure,utc_ns=[util[n] for n in ('rows','count_cases','raw_failure','utc_ns')]
    actual_path=HERE/'actual77-independent-terminal-peer-r11-v1.json'
    assert sha(actual_path)==freeze['actual77_peer_sha256']=='b0b23fe767be9ba4b4d0baf5ef7806c0aed0ba94cfcb4264fc3753e1d3b50c35'
    actual=load_json(actual_path)
    assert actual['actual77_pass'] and not actual['whole_or_full_R11_acceptance']
    actual_run=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-ACTUAL77/run-0001'
    assert all(sha(actual_run/p)==h for p,h in actual['raw_pins'].items())
    root_actual_path=HERE/'actual77-root-completed-audit.json'
    assert sha(root_actual_path)==freeze['actual77_root_sha256']=='8353e35f822cc1671d5c6faa9f153d37958af9060958256d1914941eda0cb366'
    root_actual=load_json(root_actual_path)
    assert root_actual['actual77_pass'] and not root_actual['whole_or_full_R11_acceptance']
    focus_path=HERE/'actual77-before.json'
    assert sha(focus_path)==actual['freeze_sha256']
    focus=load_json(focus_path)
    focus_delta=sorted(p for p in pins if pins[p]!=focus['actual_expected971_pins'][p])
    assert set(pins)==set(focus['actual_expected971_pins']) and focus_delta==['docs/HANDOFF.md']
    bundle_path=HERE/'candidate-bundle-source20-test24-pinned.json'
    assert sha(bundle_path)==freeze['bundle_sha256']=='f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
    bundle=load_json(bundle_path)
    assert all(pins[p]==r['candidate_sha256']==sha(Path(r['candidate'])) for p,r in bundle['paths'].items())
    prior_audit_path=GUARD/'import-runtime-v21/whole2-independent-completed-audit-r11-v1.json'
    assert sha(prior_audit_path)=='a19bd21dad1755565deb2bc613b4e4a9272bb9497792ac75bce446e3c119b45c'
    prior_audit=load_json(prior_audit_path)
    assert prior_audit['acceptance_eligible'] and all(sha(PRIOR/p)==v for p,v in prior_audit['raw_pins'].items())
    assert sha(PRIOR/'summary.json')==freeze['prior_summary_sha256']=='88497129a4b6663828f1479c96aacd4b5bff0e0c6950490c8db632d8afe30720'
    previous_pins=load_json(GUARD/'import-runtime-v21/whole2-before.json')['pins']
    changed_since_prior=sorted(p for p in pins if p not in previous_pins or pins[p]!=previous_pins[p])
    assert set(changed_since_prior)==set(bundle['paths'])|{'docs/HANDOFF.md'}
    assert set(previous_pins)|set(bundle['paths'])==set(pins)
    source_peer_path=HERE/'native-quality-source20-test21-independent-peer-r11-v1.json'
    assert sha(source_peer_path)=='ac0e5f020776287489d811d416f226ab1d2caad61c7e1802ca1cd67e56710556'
    source_peer=load_json(source_peer_path)
    assert all(pins[p]==h for p,h in source_peer['source5_pins'].items())
    assert source_peer['whole_original_SourceOperations_AST_exact'] and source_peer['legacy_publish_whole_AST_exact_after_only_native_dispatch_and_child_carry_removed']
    phase_path=HERE/'native-quality-test24-phase-delta-independent-peer-r11-v1.json'
    assert sha(phase_path)=='160431e01acf164625be8f4eab717b4289822c65621127fc701bf943f78bc86a'
    assert load_json(phase_path)['final_bundle_sha256']==sha(bundle_path)
    case_expectations={'tests/unit/ctl/test_native_guard_policy_binding.py':60,'tests/unit/ctl/test_native_risk_policy_binding.py':38,'tests/unit/ctl/test_paper_fee_wiring.py':28,'tests/unit/ctl/test_native_risk_config_source.py':35,'tests/unit/ctl/test_stage_a_wiring.py':47,'tests/unit/ctl/test_native_quality_producer.py':69,'tests/unit/marketdata/test_native_quality_inputs.py':7}
    cases={p:count_cases(ROOT/p) for p in case_expectations}
    assert all(value==(case_expectations[p],[]) for p,value in cases.items())
    assert sum(n for n,_ in cases.values())==284 and 24169+76==24245
    summary = json.loads((RUN / 'summary.json').read_text())
    assert summary['label'] == 'R11-NATIVE-QUALITY' and summary['run'] == 'run-0001' and summary['head'] == head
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
        assert report['steps']['snapshot']['files'] == 972 and report['steps']['snapshot']['skipped'] == 0
        assert [line for line in text.splitlines() if line.startswith('===== install:')] == [install]
        chronology[name] = utc_ns(report['started_utc']) - observation['freeze_mtime_ns']
        assert chronology[name] > 0
    tools = reports['tools']['steps']
    assert set(tools) == {'snapshot', 'install', 'ruff-check', 'ruff-format', 'mypy', 'lint-imports', 'lock-verify'}
    need(all(r['exit'] == 0 for n, r in tools.items() if n not in {'mypy','lint-imports'}), 'all ordinary tools except original mypy and new lint-imports pass')
    need(tools['lint-imports']['exit']==1,'new lint-imports terminal failure preserved')
    lint_text=texts['tools'].split('===== lint-imports:',1)[1].split('===== lock-verify:',1)[0]
    broken=[line.removesuffix(' BROKEN') for line in lint_text.splitlines() if line.endswith(' BROKEN')]
    assert broken==['AR-R-01: engines never import adapters','AR-D-01: core sub-packages form no import cycle','AR-D-08: market data imports L0 ports, never adapters, admin or config','AR-P-04: the risk engine imports no other core package and no satellite']
    assert 'Contracts: 16 kept, 4 broken.' in lint_text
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
    expected_counts = {'collect': 3, 'failed': 9, 'passed': 24241, 'skipped': 115}
    new_common={
        'tests/unit/marketdata/test_static_rules.py::test_a_module_imports_only_the_standard_library_pydantic_and_the_layers_below[publisher]':'ad8d18c611e84917891caa7f859fe3b76b307dab503d4b70a466f2a836415599',
        'tests/unit/marketdata/test_static_rules.py::test_the_hub_never_imports_the_adapters_the_ctl_or_the_registry':'8294172b28c4655f20d0a80e428f2e3f65a0d491bb361458c27017e7102be5d2',
        'tests/unit/marketdata/test_static_rules.py::test_every_public_class_and_function_has_a_docstring':'2c0eb3a4871b317b6c2f6c021a2a0764e1bccab9eb12d0d51a06cc95a4e8bc08'}
    import_id='tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract'
    import_hash={'A':'91313a5283b667090c5479f820746dc4547fae0411dbf6d03962041ec57fc53e','B':'1656657adcd9ac4c748d21b71f852f1207ab2df44e6fc8631e3e64337c0c2741'}
    new_per_leg={leg:{**new_common,import_id:import_hash[leg]} for leg in ('A','B')}
    assert summary['verdict']=='RED' and len(summary['findings'])==9
    assert set(summary['findings'])=={'step lint-imports failed with exit 1: ports.'}|{f'new pytest failed in leg {leg}: {node}' for leg in ('A','B') for node in new_per_leg[leg]}
    for leg in ('A', 'B'):
        name = 'pytest-' + leg
        assert set(reports[name]['steps']) == {'snapshot', 'install', name}
        step, report = reports[name]['steps'][name], reports[name]['steps'][name]['report']
        command = f'===== {name}: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-{name}.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q'
        assert [line for line in texts[name].splitlines() if line.startswith('===== ' + name + ':')] == [command]
        need(step['exit'] == report['exit_status'] == 1 and report['outcomes'] == summary['counts'][name] == expected_counts, 'RED24241 plus9failed3collect115skip terminal totals:' + name, report['outcomes'])
        need(report['deselected'] == 0 and report['skips'] == skips, 'zero deselect/exact115 skip reasons:' + name)
        expected_failures = {(r['id'], r['kind']): r['fingerprint'] for r in ledger['pytest'] if r['leg'] == leg}
        actual = {(r['id'], r['kind']): r['fingerprint'] for r in report['failures']}
        need(all(actual.get(key)==value for key,value in expected_failures.items()),'all8 original failure IDs/fingerprints exact:' + name)
        expected_new={(node,'failed'):value for node,value in new_per_leg[leg].items()}
        need(len(report['failures'])==len(actual)==12 and actual==expected_failures|expected_new,'exact4 additional failures with original8 preserved:' + name)
        reconstructed = []
        for failure in report['failures']:
            full = raw_failure(texts[name], failure)
            fingerprint = digest('\n'.join(full).encode('utf-8', errors='backslashreplace'))
            assert fingerprint == failure['fingerprint'] and [line[:400] for line in full[:80]] == failure['lines']
            reconstructed.append({'id': failure['id'], 'kind': failure['kind'], 'fingerprint': fingerprint, 'full_E_lines': full})
            all_failures.append({**failure, 'leg': leg})
        need('24241 passed' in texts[name] and '9 failed' in texts[name] and '115 skipped' in texts[name] and '3 errors' in texts[name], 'raw terminal observed RED totals:' + name)
        need(not any(r['id'].split('::')[0] in cases for r in report['failures']), 'new/retained five module cases not concealed by failure:' + name)
        per_leg[leg] = {'outcomes': report['outcomes'], 'skips': report['skips'], 'deselected': report['deselected'], 'command': command, 'full_raw_failure_reconstructions': reconstructed}
    observed = json.loads((RUN / 'observed-ledger.json').read_text())
    failures = json.loads((RUN / 'failures.json').read_text())
    for doc in (observed, failures):
        assert doc['head'] == head and doc['label'] == freeze['label'] and doc['run'] == 'run-0001'
    expected_observed_pytest=ledger['pytest']+[{'id':node,'kind':'failed','leg':leg,'fingerprint':fingerprint,'owner':'UNOWNED','reason':''} for leg in ('A','B') for node,fingerprint in new_per_leg[leg].items()]
    need(rows(observed['pytest'],('id','kind','leg'))==rows(expected_observed_pytest,('id','kind','leg')),'observed pytest ledger has only exact8 original plus4 new each leg')
    for name,keys in (('mypy',('file','code','message')),('skips',('reason',))):
        need(rows(observed[name],keys)==rows(ledger[name],keys),'complete original observed ledger exact:'+name)
    assert rows(failures['failures'], ('id', 'kind', 'leg')) == rows(all_failures, ('id', 'kind', 'leg'))
    for p in ('summary.json', 'observed-ledger.json', 'failures.json'):
        raw_pins[p] = sha(RUN / p)
    # Only two declared domain extensions changed; original operations/old functions have pinned exact AST proof.
    assert all(pins[p]==v for p,v in previous_pins.items() if p.startswith('src/trader_domain/') and p not in bundle['paths'])
    assert pins['src/trader/risk/engine.py']==previous_pins['src/trader/risk/engine.py']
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
    stable()
    assert observation['freeze_mtime_ns']==freeze_path.stat().st_mtime_ns
    assert sha(freeze_path)=='6a648a6b5902348dedb68fdef774ca2e115e934d30f4995e7c377205091c3368'
    acceptance=False
    assert not findings, findings
    source_boundary={}
    for label in ('src/trader/marketdata/publisher.py','src/trader/risk/market_source.py'):
        tree=ast.parse((ROOT/label).read_bytes())
        source_boundary[label]={'sha256':sha(ROOT/label),'upward_admin_imports':[{'line':node.lineno,'module':node.module,'names':[x.name for x in node.names]} for node in ast.walk(tree) if isinstance(node,ast.ImportFrom) and node.module=='trader.admin.ctl.market_source']}
    missing=[]
    for path in sorted((ROOT/'src/trader/marketdata').glob('*.py')):
        if path.name=='__init__.py': continue
        for node in ast.walk(ast.parse(path.read_bytes())):
            if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                private=node.name.startswith('_') and not node.name.startswith('__')
                if not private and ast.get_docstring(node) is None:missing.append(path.stem+'.'+node.name)
    assert missing==['publisher.__init__','publisher.admission','publisher.links','publisher.tracked_since_mono_ns','publisher.activity_rate','publisher.proofs','publisher.link_of','publisher.facts','publisher.repaired','publisher.resume_pending','publisher.pending_proof']
    assert len(source_boundary['src/trader/marketdata/publisher.py']['upward_admin_imports'])==2
    assert len(source_boundary['src/trader/risk/market_source.py']['upward_admin_imports'])==4
    stable()
    result={'schema':'same-r11-native-quality-independent-whole-completed-RED-audit-v3','reviewer':'/root/r11_feasibility','head_origin':head,
        'source971_SAME2_inventory972_hashonly_exact_before_after':True,'freeze_sha256':sha(freeze_path),'observation_sha256':sha(observation_path),'host_receipt_sha256':sha(host_path),
        'actual77_peer_sha256':sha(actual_path),'candidate_source20_test24_sha256':sha(bundle_path),'prior_guard_whole2_sha256':sha(prior_audit_path),'focus_to_whole_delta':focus_delta,'changed_since_prior_whole':changed_since_prior,
        'raw_pins':raw_pins,'pytest':per_leg,'tools':tools,'actual_selected_module_AST_counts':cases,'software_pre_snapshot_UTC_minus_freeze_mtime_ns':chronology,
        'chronology_boundary':'Same-host software UTC/freeze mtime only; one metadata observation, no raw partial read or daemon attestation.',
        'original_failure8_mypy6_skips115_ledger_or_baseline_waiver':False,'ledger_sha256':digest(ledger_bytes),'original68_baseline_receipts_retained_no_rerun':True,
        'gate_verdict':summary['verdict'],'gate_findings':summary['findings'],'audit_findings':findings,'acceptance_eligible':acceptance,
        'RED_expected_evidence_complete':True,'forecast_passes_per_leg':24245,'observed_passes_per_leg':24241,'new_failures_per_leg':new_per_leg,'broken_import_contracts':broken,'lint_imports_complete_raw':lint_text,'source_boundary_evidence':source_boundary,'missing_public_docstrings':missing,
        'prepared_GREEN_auditor_preserved_unexecuted':{'path':'audit_whole_native_quality_independent_r11_v1.py','sha256':'09cb28d762207aa4ac783284ef4eb327a37198ac1e4fb7eb393b7368c552dae5'},
        'source_finding':'Nativequality source introduced upward imports from publisher/risk.market_source to admin.ctl.market_source, including TYPE_CHECKING and local fixed-operation imports. Existing contracts detect actual adapter/core cycles. The private frozen-input helper has11 publicly named methods without docstrings; original static scanner traverses private class bodies. These are source regressions, not new ledger exceptions.',
        'scope':'Native monotonic quality producer/history/fullrootCAS only. FullR11/69/18P/evaluate-recheck/nativeUTCconsumers/sessionrouting/nonflat/durableorders/protection/economic acceptance remain incomplete.',
        'auditor_sha256':sha(Path(__file__))}
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'receipt':str(output),'sha256':sha(output),'acceptance_eligible':acceptance,'gate_verdict':summary['verdict'],'audit_findings':findings}))

if __name__=='__main__':
    main()
