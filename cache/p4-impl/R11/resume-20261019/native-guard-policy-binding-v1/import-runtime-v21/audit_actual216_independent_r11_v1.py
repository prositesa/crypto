"""Prepared terminal-only independent audit; no product imports or reruns."""
import ast
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
RUN = ROOT / '.cache/linux-gate/R11-GUARD-IMPORT-RUNTIME-ACTUAL216/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_text(encoding='utf-8'))
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()


def main():
    output = HERE / 'actual216-independent-completed-peer-r11-v1.json'
    assert not output.exists()
    # The terminal host receipt must exist before any raw run log is opened.
    host_path = HERE / 'actual216-host-result.json'
    host = load(host_path)
    assert host['exit'] == 0 and host['raw_audits_required']
    freeze_path = HERE / 'actual216-before.json'
    assert sha(freeze_path) == 'bdc45dbe58218ab85537f376c80f06825da2c08c6513e3a2054cc50d6834f973' == host['freeze_sha256']
    freeze = load(freeze_path)
    adoption_path = HERE / 'actual3-adoption.json'
    assert sha(adoption_path) == '812022b684194b05111c6f05a526a941c44a6b71ecfbf3ed91a266425a36f347'
    adoption = load(adoption_path)
    candidate_path = HERE / 'candidate.json'
    assert sha(candidate_path) == freeze['candidate_sha256'] == 'da46278d4aff1aeeb3c5255ecf9838afcdac753c281dab37bf990b1b4c7a6591'
    candidate = load(candidate_path)
    pins = freeze['actual_expected969_pins']
    memories = freeze['shared_memory_pins']
    extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert len(pins) == 969 and len(memories) == 2 and set(extras) == {'.claude/settings.local.json'}
    assert all(freeze[k] == value for k, value in adoption.items())
    observer_path = PARENT / 'observe_whole_guard_freeze_v18.py'
    assert sha(observer_path) == 'd842f5b4c3f1929618dd590eb8e87e8a398bac7993f0f45069bdcbd2709de07f'
    inventory = runpy.run_path(str(observer_path), run_name='audit_metadata_only')['inventory']

    def stable():
        assert all(sha(ROOT / name) == value for name, value in pins.items())
        assert all(sha(Path(name)) == value for name, value in memories.items())
        assert all(sha(ROOT / name) == value for name, value in extras.items())
        assert inventory() == set(pins) | set(extras)
        assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['published_claim_head'] == '18c7e3b60287e5a860ba3b1106cfed17d0148b39'
        assert git('status', '--porcelain') == freeze['status']
        assert set(git('diff', '--name-only').splitlines()) == set(freeze['adopted_paths']) == set(candidate['paths'])
        assert not git('diff', '--cached', '--name-only')
        assert not git('ls-files', '--others', '--exclude-standard')
        tracked = set(subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')) - {''}
        assert tracked == set(pins)

    stable()
    old_freeze = load(HERE / 'before-repair2.json')
    assert sha(HERE / 'before-repair2.json') == '4051ac26216635651e8e04d25ac372a15d693fffaa1eed67b4d3606dc18c872f'
    changed = {name for name in pins if old_freeze['pins'][name] != pins[name]}
    assert changed == set(candidate['paths']) and len(changed) == 3
    for name, row in candidate['paths'].items():
        assert old_freeze['pins'][name] == row['old_sha256']
        assert pins[name] == row['candidate_sha256'] == sha(HERE / 'source' / name)
    for name, value in freeze['review_pins'].items():
        assert sha(HERE / name) == value
    assert freeze['review_pins']['runtime-binding-v21-final-cache-peer-r11-v1.json'] == 'b0bc36aad581a5d3e1a7d186f265eb1f61a8de7e668ccc30c5f119285f485bc3'
    tests = [
        'tests/unit/ctl/test_native_guard_policy_binding.py',
        'tests/unit/ctl/test_native_risk_policy_binding.py',
        'tests/unit/ctl/test_paper_fee_wiring.py',
        'tests/unit/ctl/test_native_risk_config_source.py',
        'tests/unit/ctl/test_stage_a_wiring.py',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_publication_after_guard_prepare_preserves_the_winner_and_refuses_rebase',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_before_guard_cas_preserves_the_winner',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_after_activation_keeps_guard_current',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_current_financial_and_config_changes_fail_closed_without_erasing_history',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_historical_duplicate_and_sticky_close_use_no_current_source_or_factory',
        'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src',
    ]
    assert len(tests) == len(set(tests)) == 11
    counts = {}
    for selector in tests:
        path, *function = selector.split('::')
        tree = ast.parse((ROOT / path).read_bytes())
        value = 0
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_') or function and node.name != function[0]:
                continue
            count = 1
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
                    assert isinstance(dec.args[1], (ast.List, ast.Tuple))
                    count *= len(dec.args[1].elts)
            value += count
        counts[selector] = value
    assert list(counts.values())[:5] == [60, 38, 28, 35, 47] and sum(counts.values()) == freeze['expected_cases'] == 216
    command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--label', 'R11-GUARD-IMPORT-RUNTIME-ACTUAL216', '--leg', 'B', '--', '--tb=line', *tests]
    assert command == host['command'] == freeze['command']
    assert host['all969_same2_inventory970_hashonly_and_head_status_exact'] and not host['whole_or_full_R11_acceptance']
    raw_path, summary_path = RUN / 'pytest-B.log', RUN / 'summary.json'
    raw, summary = raw_path.read_text(encoding='utf-8'), load(summary_path)
    markers = [json.loads(line[len('LINUX-GATE-RESULT '):]) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(markers) == 1
    linux = markers[0]
    assert set(summary) == {'label', 'head', 'verdict', 'findings', *linux}
    assert all(summary[key] == value for key, value in linux.items())
    assert summary['label'] == freeze['label'] == 'R11-GUARD-IMPORT-RUNTIME-ACTUAL216'
    assert summary['head'] == freeze['published_claim_head'] and summary['verdict'] == 'GREEN' and summary['findings'] == []
    assert linux['python'] == '3.14.8' and linux['machine'] == 'x86_64'
    assert set(linux['steps']) == {'snapshot', 'install', 'pytest-B'}
    assert linux['steps']['snapshot']['files'] == 970 and linux['steps']['snapshot']['skipped'] == 0
    assert all(linux['steps'][name]['exit'] == 0 for name in linux['steps'])
    install = '===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work'
    assert [line for line in raw.splitlines() if line.startswith('===== install:')] == [install]
    pytest_command = '===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q --tb=line ' + ' '.join(tests)
    assert [line for line in raw.splitlines() if line.startswith('===== pytest-B:')] == [pytest_command]
    report = linux['steps']['pytest-B']['report']
    assert report == {'exit_status': 0, 'outcomes': {'passed': 216}, 'deselected': 0, 'failures': [], 'skips': {}}
    assert '216 passed in ' in raw
    statics_path = HERE / 'actual-statics-run0001/receipt.json'
    assert sha(statics_path) == freeze['statics_sha256'] == 'ac2591ef71acfbc2cbf9014339590d0afb1e93291fc97ca457c86e87ec9cdcb6'
    statics = load(statics_path)
    assert statics['adoption_sha256'] == sha(adoption_path) and statics['all969_same2_inventory970_exact']
    assert len(statics['checks']) == 3
    static_raw_pins = {}
    for row in statics['checks']:
        assert row['exit'] == 0
        for stream in ('stdout', 'stderr'):
            path = statics_path.parent / (row['label'] + '.' + stream)
            assert sha(path) == row[stream + '_sha256']
            static_raw_pins[path.name] = sha(path)
        assert (statics_path.parent / (row['label'] + '.stderr')).read_bytes() == b''
    red_path = PARENT / 'whole-independent-completed-red-audit-01a16039-v20.json'
    assert sha(red_path) == '45f054beb78a56f3f88d1710895707b699e88ba9214400dd1c90e4f380acf800'
    assert load(red_path)['gate_verdict'] == 'RED' and not load(red_path)['acceptance_eligible']
    assert pins['scripts/linux_ledger.json'] == old_freeze['pins']['scripts/linux_ledger.json'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
    image = json.loads(subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{json .Id}}', 'trader-linux-test:c4c2f8cdce5c'], cwd=ROOT))
    assert image == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    stable()
    result = {'schema': 'same-r11-runtime-binding-actual216-independent-terminal-peer-v1', 'reviewer': '/root/r11_feasibility', 'actual216_pass': True, 'whole_or_full_R11_acceptance': False, 'source969_SAME2_inventory970_hashonly_head_status_exact_before_after': True, 'actual3_candidate21_and_other966_exact': True, 'candidate_sha256': sha(candidate_path), 'freeze_sha256': sha(freeze_path), 'host_receipt_sha256': sha(host_path), 'adoption_sha256': sha(adoption_path), 'raw_pins': {'pytest-B.log': sha(raw_path), 'summary.json': sha(summary_path)}, 'actual_statics_sha256': sha(statics_path), 'static_raw_pins': static_raw_pins, 'selected_case_counts': counts, 'pytest_report': report, 'runtime': {'python': linux['python'], 'machine': linux['machine'], 'max_rss_kib': linux['max_rss_kib'], 'seconds': linux['steps']['pytest-B']['seconds']}, 'image_current_accepted_tag': image, 'old_whole_RED_preserved_sha256': sha(red_path), 'next_required': 'Source checkpoint/sync, normal authoritative whole24169 both legs and terminal audits; no acceptance carried from old whole RED.', 'auditor_sha256': sha(Path(__file__)), 'tests_product_imports_reruns_or_actual_source_writes_by_peer': False}
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps({'receipt': str(output), 'sha256': sha(output), 'actual216_pass': True, 'whole_or_full_R11_acceptance': False}))


if __name__ == '__main__':
    main()
