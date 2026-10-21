"""Independent completed combined raw/source audit; no product imports or tests."""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import ast
import hashlib
import json
import re
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
FREEZE = HERE / 'combined-before-01a16039.json'
FREEZE_SHA = 'ee7781d09cf576601634c0b5f044bee22199bad8e96310d669d959106b794afd'
OBSERVATION = HERE / 'combined-preterminal-peer-observation-01a16039.json'
OBSERVATION_SHA = 'b31b5d4f639972bf05164c40206c2557ca4d9fb515a1c180322423962d950965'
RUN = ROOT / '.cache/linux-gate/R11-STAGEA-MINIMUM/run-0001'
PRIOR = ROOT / '.cache/linux-gate/R11-MODEL-FEES/run-0006'
EXPECTED = {'collect': 3, 'failed': 5, 'passed': 24071, 'skipped': 115}
SHA = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
HASH = lambda data: hashlib.sha256(data).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT)
ERRORS = []


def need(condition, check, detail=None):
    if not condition:
        ERRORS.append({'check': check, 'detail': detail})


def rows(items, fields):
    result = {tuple(item[f] for f in fields): item for item in items}
    assert len(result) == len(items), 'Duplicate evidence rows'
    return result


def count_cases(path):
    total, tree = 0, ast.parse(path.read_bytes())
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
            continue
        count = 1
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
                assert len(dec.args) >= 2 and isinstance(dec.args[1], (ast.List, ast.Tuple))
                assert not any(isinstance(n, ast.Starred) for n in dec.args[1].elts)
                count *= len(dec.args[1].elts)
        total += count
    exemptions = [ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in {'skip', 'skipif', 'xfail'}]
    return total, exemptions


def utc_ns(value):
    m = re.fullmatch(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(?:Z|\+00:00)', value)
    assert m is not None
    parsed = datetime.strptime(m[1], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)
    elapsed = parsed - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (elapsed.days * 86400 + elapsed.seconds) * 10**9 + int((m[2] or '').ljust(9, '0'))


def raw_failure(text, failure):
    # Pytest's internal '_ _ _' traceback separator is not a failure heading.
    heading = re.compile(r'^_+ ([A-Za-z].*?) _+$')
    wanted = 'ERROR collecting ' + failure['id'] if failure['kind'] == 'collect' else failure['id'].split('::')[-1]
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if (m := heading.fullmatch(line)) and m[1] == wanted]
    assert len(starts) == 1, wanted
    start = starts[0] + 1
    end = next((i for i in range(start, len(lines)) if heading.fullmatch(lines[i]) or lines[i].startswith('===')), len(lines))
    errors = [line for line in lines[start:end] if line.startswith('E ')]
    assert errors, wanted
    normalizers = (
        (re.compile(r'0x[0-9a-fA-F]+'), '0x?'),
        (re.compile(r'''(?:/scratch|/tmp|/var/tmp)/[^\s'"`,;:()\[\]{}]*'''), '<tmp>'),
        (re.compile(r'\.py:\d+'), '.py:N'),
        (re.compile(r'\bline \d+'), 'line N'),
        (re.compile(r'\bpid[=: ]+\d+'), 'pid=N'),
    )
    out = []
    for line in errors:
        for pattern, replacement in normalizers:
            line = pattern.sub(replacement, line)
        out.append(line.rstrip())
    return out


def main():
    output = HERE / 'combined-independent-full-audit-01a16039.json'
    assert not output.exists()
    # Parent terminal signal is required before invoking this helper. An actual
    # terminal host receipt is independently required here, never a partial log.
    host_path = HERE / 'combined-host-01a16039-receipt.json'
    host = json.loads(host_path.read_text())
    assert host['exit'] in (0, 1)
    assert SHA(FREEZE) == FREEZE_SHA and SHA(OBSERVATION) == OBSERVATION_SHA
    freeze, observation = json.loads(FREEZE.read_text()), json.loads(OBSERVATION.read_text())
    pins = freeze['pins']
    paths = set(filter(None, git('ls-files', '-z').decode().split('\0')))
    before = {p: SHA(ROOT / p) for p in pins}
    memory_before = {p: SHA(Path(p)) for p in freeze['shared_memory_pins']}
    head, origin = [git('rev-parse', revision).decode().strip() for revision in ('HEAD', 'origin/main')]
    status = git('status', '--porcelain').decode().strip()
    need(len(pins) == 967 and paths == set(pins) and before == pins, 'all967 actual tracked paths and bytes exact BEFORE')
    need(memory_before == freeze['shared_memory_pins'] and len(memory_before) == 2, 'same existing memory2 exact BEFORE')
    need(head == origin == freeze['head'] == freeze['origin'] and status == freeze['status'] == '', 'published clean HEAD/origin exact')
    need(observation['head'] == head and observation['origin'] == origin and observation['source967_exact_now'] and observation['same2_memory_exact_now'], 'preterminal independent source observation exact')
    need(observation['freeze_sha256'] == FREEZE_SHA and FREEZE.stat().st_mtime_ns == observation['freeze_last_write_ns'], 'freeze bytes and observed mtime exact')
    need(SHA(HERE / 'run_combined_gate_01a16039.py') == observation['host_runner_sha256'], 'observed synchronous host driver retained')
    need(host['freeze_sha256'] == FREEZE_SHA and host['all967_tracked_bytes_unchanged'] and host['same_existing_memory2_unchanged'] and host['head_origin_status_unchanged'], 'terminal host receipt exact immutable actual source')
    need(host['command'] == ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'gate', '--label', 'R11-STAGEA-MINIMUM'], 'ordinary authoritative host command')

    prior_receipt = BASE / 'fee-model-v1/independent-fullgate-review-01a15df5-run0006.json'
    prior_root = BASE / 'risk-config-source-v1/full-gate-root-audit-run0006.json'
    prior_freeze = BASE / 'risk-config-source-v1/fullgate-before.json'
    need(SHA(prior_receipt) == '8f9497d024c95e4a4bc9270415e8e27468b157e58d3bab0dbc6d32185ede64e6' and SHA(prior_root) == '097495cf70ff6b22c5a481f4a49ff080119abd7f6bc39b90d179afe66b6c1143' and SHA(prior_freeze) == 'bc4fd9aa3b379837bb9abe83ec64f15b4dab0a34ccb4acd7ee1b41672246f859', 'accepted prior full0006 independent/root/freeze retained')
    old = json.loads(prior_receipt.read_text())
    old_pins = json.loads(prior_freeze.read_text())['pins']
    need(old['gate_verdict'] == 'GREEN' and old['acceptance_eligible'] and not old['gate_findings'], 'prior full0006 accepted')
    need(all(SHA(PRIOR / p) == value for p, value in old['raw_sha256'].items()), 'all accepted prior full0006 raw bytes retained')
    changed = sorted(n for n in old_pins if old_pins[n] != pins.get(n))
    allowed_changes = ['docs/HANDOFF.md', 'docs/research/ai-providers.md', 'docs/spec/readme-answers.md', 'src/trader/admin/ctl/market_source.py', 'src/trader/risk/engine.py', 'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py', 'tests/unit/ctl/test_market_loopback_hub.py', 'tests/unit/ctl/test_stage_a_wiring.py']
    need(changed == allowed_changes and set(pins) - set(old_pins) == {'tests/unit/risk/test_engine_feasibility.py'} and not set(old_pins) - set(pins), 'only published documented nine changed plus minimum newtest since accepted full0006', changed)
    cases = {p: count_cases(ROOT / p) for p in ('tests/unit/ctl/test_stage_a_wiring.py', 'tests/unit/ctl/test_market_loopback_hub.py', 'tests/unit/risk/test_engine_feasibility.py')}
    need(cases == {'tests/unit/ctl/test_stage_a_wiring.py': (47, []), 'tests/unit/ctl/test_market_loopback_hub.py': (3, []), 'tests/unit/risk/test_engine_feasibility.py': (56, [])}, 'actual finite case counts/no exemptions exact', cases)
    need(old['independently_expected_passed_each_leg'] == 23992 and 23992 + (47 - 26) + (3 - 1) + 56 == freeze['expected_passed_each_leg'] == 24071, 'independent original23992+StageA21+loopback2+minimum56=24071')
    focused_receipt = HERE / 'focused-root-audit-run0002.json'
    focused_freeze = HERE / 'focused-before-v2.json'
    need(SHA(focused_receipt) == '71eed334517e5d3bcd278aa95f88794f0ea2cc9c11d0bc677fc331c9e2405b98' and SHA(focused_freeze) == '2f04248d34ae38b85470c059a53c8e5d005a6f20b7e98206059f9b2fcb2840a7', 'focused3100 acceptance and freeze retained')
    focus = json.loads(focused_receipt.read_text())
    focus_pins = json.loads(focused_freeze.read_text())['pins']
    focus_delta = sorted(p for p in pins if focus_pins.get(p) != pins[p])
    need(set(focus_pins) == set(pins) and focus_delta == ['docs/HANDOFF.md'] and focus['actual_outcomes'] == {'passed': 3100}, 'only HANDOFF changed from focused3100 to full967 freeze', focus_delta)
    focus_run = ROOT / '.cache/linux-gate/R11-MINIMUM-FEASIBILITY/run-0002'
    need(all(SHA(focus_run / p) == value for p, value in focus['raw_sha256'].items()), 'focused3100 raw retained')

    summary = json.loads((RUN / 'summary.json').read_text())
    need(summary['head'] == head and summary['label'] == freeze['label'] and summary['run'] == 'run-0001', 'complete full run identity')
    need(summary['verdict'] == 'GREEN' and summary['findings'] == [] and host['exit'] == 0, 'full gate acceptance requires raw GREEN no findings exit0', summary['findings'])
    old_summary = json.loads((PRIOR / 'summary.json').read_text())
    need(summary['image'] == old_summary['image'] and summary['image']['id'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba', 'accepted immutable Linux image exact')
    need(summary['locks'] == old_summary['locks'] == {p: pins[p] for p in summary['locks']}, 'accepted lockfiles exact')
    ledger_bytes = (ROOT / 'scripts/linux_ledger.json').read_bytes()
    ledger = json.loads(ledger_bytes)
    need(HASH(ledger_bytes) == pins['scripts/linux_ledger.json'] == old_pins['scripts/linux_ledger.json'] == summary['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa', 'exact original ledger, no waiver')
    need(summary['baseline_sha256'] == old_summary['baseline_sha256'] and pins['scripts/linux_gate.py'] == old_pins['scripts/linux_gate.py'], 'accepted baseline and authoritative runner unchanged')
    git_ledger = git('show', head + ':scripts/linux_ledger.json')
    need(ledger_bytes.replace(b'\r\n', b'\n') == git_ledger, 'Git LF/local CRLF ledger boundary only')
    need(set(summary['containers']) == {'tools', 'pytest-A', 'pytest-B'}, 'three ordinary full containers')
    raw_hashes, reports, texts, chronology = {}, {}, {}, {}
    install = '===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work'
    for name in ('tools', 'pytest-A', 'pytest-B'):
        path = RUN / (name + '.log')
        text = texts[name] = path.read_text(encoding='utf-8')
        raw_hashes[path.name] = SHA(path)
        markers = [line.removeprefix('LINUX-GATE-RESULT ') for line in text.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
        assert len(markers) == 1, 'Terminal sole raw marker required:' + name
        report = reports[name] = json.loads(markers[0])
        container = summary['containers'][name]
        need(report['python'] == container['python'] == '3.14.8' and report['machine'] == container['machine'] == 'x86_64', 'Linux Python3.14.8/x86_64:' + name)
        need(report['started_utc'] == container['started_utc'] and report['max_rss_kib'] == container['max_rss_kib'], 'raw/summary start and RSS exact:' + name)
        chronology[name] = utc_ns(report['started_utc']) - observation['freeze_last_write_ns']
        need(chronology[name] > 0, 'freeze mtime precedes software pre-snapshot UTC:' + name, chronology[name])
        need({n: step['seconds'] for n, step in report['steps'].items()} == container['durations'], 'all raw/summary durations exact:' + name)
        need(report['steps']['snapshot']['exit'] == report['steps']['install']['exit'] == 0 and report['steps']['snapshot']['skipped'] == 0 and report['steps']['snapshot']['files'] >= 967, 'whole ordinary snapshot/install:' + name)
        need([line for line in text.splitlines() if line.startswith('===== install:')] == [install], 'normal offline editable /work install:' + name)
    tools = reports['tools']['steps']
    need(set(tools) == {'snapshot', 'install', 'ruff-check', 'ruff-format', 'mypy', 'lint-imports', 'lock-verify'}, 'ordinary whole static tools')
    need(all(step['exit'] == 0 for name, step in tools.items() if name != 'mypy'), 'all non-mypy tools zero')
    commands = [line for line in texts['tools'].splitlines() if line.startswith('===== ') and line not in {'===== snapshot', install}]
    need(commands == ['===== ruff-check: ruff check .', '===== ruff-format: ruff format --check .', '===== mypy: mypy --strict', '===== lint-imports: lint-imports --cache-dir .cache/import-linter-linux', '===== lock-verify: python -I scripts/lock.py verify'], 'ordinary full static commands no exemptions', commands)
    expected_mypy = Counter({(r['file'], r['code'], r['message']): r['count'] for r in ledger['mypy']})
    actual_mypy = Counter()
    for error in tools['mypy']['errors']:
        matches = [key for key in expected_mypy if error['file'] == key[0] and error['code'] == key[1] and error['message'].startswith(key[2])]
        need(len(matches) == 1, 'unique original known mypy diagnostic', error)
        if len(matches) == 1:
            actual_mypy[matches[0]] += 1
    need(tools['mypy']['exit'] == 1 and actual_mypy == expected_mypy and sum(actual_mypy.values()) == 6, 'original six mypy diagnostics exact')
    mypy_pattern = re.compile(r'^(.+?):(\d+): error: (.+)  \[([^\]]+)\]$')
    raw_mypy = Counter((m[1], int(m[2]), m[4], m[3]) for line in texts['tools'].splitlines() if (m := mypy_pattern.fullmatch(line)))
    need(raw_mypy == Counter((r['file'], r['line'], r['code'], r['message']) for r in tools['mypy']['errors']), 'mypy raw full text/report exact')
    skips = {r['reason']: r['ceiling'] for r in ledger['skips']}
    need(sum(skips.values()) == 115, 'original115 skip ceilings')
    failures_all, per_leg = [], {}
    for leg in ('A', 'B'):
        name = 'pytest-' + leg
        need(set(reports[name]['steps']) == {'snapshot', 'install', name}, 'whole pytest steps:' + name)
        step, report = reports[name]['steps'][name], reports[name]['steps'][name]['report']
        command = f'===== {name}: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-{name}.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q'
        need([line for line in texts[name].splitlines() if line.startswith('===== ' + name + ':')] == [command], 'whole pytest command no selectors:' + name)
        need(step['exit'] == report['exit_status'] == 1 and report['outcomes'] == summary['counts'][name] == EXPECTED, 'exact full24071 and original ledger totals:' + name, report['outcomes'])
        need(report['deselected'] == 0 and report['skips'] == skips, 'zero deselect/exact skip reasons:' + name)
        expected_failures = {(r['id'], r['kind']): r['fingerprint'] for r in ledger['pytest'] if r['leg'] == leg}
        actual = {(r['id'], r['kind']): r['fingerprint'] for r in report['failures']}
        need(len(report['failures']) == len(actual) == 8 and actual == expected_failures, 'exact original8 fingerprints, no new failures:' + name)
        reconstructed = []
        for failure in report['failures']:
            full = raw_failure(texts[name], failure)
            fingerprint = HASH('\n'.join(full).encode('utf-8', errors='backslashreplace'))
            need(fingerprint == failure['fingerprint'] and [line[:400] for line in full[:80]] == failure['lines'], 'complete raw E-lines hash and stored prefix:' + name + '/' + failure['id'])
            reconstructed.append({'id': failure['id'], 'kind': failure['kind'], 'fingerprint': fingerprint, 'full_E_lines': full})
            failures_all.append({**failure, 'leg': leg})
        need('24071 passed' in texts[name] and '115 skipped' in texts[name] and '3 errors' in texts[name], 'raw terminal totals:' + name)
        need(not any(r['id'].split('::')[0] in cases for r in report['failures']), 'new cases not hidden by test or collection failure:' + name)
        per_leg[leg] = {'outcomes': report['outcomes'], 'deselected': report['deselected'], 'skips': report['skips'], 'command': command, 'full_raw_reconstructions': reconstructed}
    observed = json.loads((RUN / 'observed-ledger.json').read_text())
    failures_doc = json.loads((RUN / 'failures.json').read_text())
    for doc in (observed, failures_doc):
        need(doc['head'] == head and doc['label'] == freeze['label'] and doc['run'] == 'run-0001', 'observed-ledger/failures run identity')
    for field, keys in (('mypy', ('file', 'code', 'message')), ('skips', ('reason',)), ('pytest', ('id', 'kind', 'leg'))):
        need(rows(observed[field], keys) == rows(ledger[field], keys), 'complete observed ledger original exact:' + field)
    need(rows(failures_doc['failures'], ('id', 'kind', 'leg')) == rows(failures_all, ('id', 'kind', 'leg')) and len(failures_all) == 16, 'all16 complete failures exactly represented')
    for name in ('summary.json', 'observed-ledger.json', 'failures.json'):
        raw_hashes[name] = SHA(RUN / name)
    compatibility_path = HERE / 'original-compat-after-minimum-linux-run0001.json'
    need(SHA(compatibility_path) == 'b8ee5b5e6f376d6f91219f4ba9492d40d4d7985239df7566f9b6deb09840cde3', 'completed unchanged minimum legacy68 comparison retained')
    compatibility = json.loads(compatibility_path.read_text())
    compat_root = json.loads((HERE / 'compat-root-audit-run0001.json').read_text())
    need(SHA(HERE / 'compat-root-audit-run0001.json') == '75231e50f489b0a0aa318970a6eaf18dc6cc3232389fdafa6a48622c1373b932', 'minimum legacy68 raw/root audit retained')
    need(all(SHA(ROOT / '.cache/linux-gate/R11-MINIMUM-COMPAT/run-0001' / p) == value for p, value in compat_root['raw_pins'].items()), 'minimum legacy68 raw artifacts retained')
    need(compat_root['all68_byte_equal'] and compat_root['no_mismatches'] and compat_root['compared_contexts'] == 8, 'eight contexts all68 original byte equality')
    original_dir = BASE / 'fee-model-v1/original-compat-b9cfb943'
    need(SHA(original_dir / 'manifest.json') == '43d5c527421688ef574f4cd5cb31051d645305ff5a458a198e4317ed7525af8a' == compatibility['original_baseline_manifest_sha256'], 'immutable original68 manifest exact')
    manifest = json.loads((original_dir / 'manifest.json').read_text())
    need(len(manifest['files']) == len(compatibility['comparisons']) == 68 and len(manifest['contexts']) == compatibility['original_contexts_count'] == 8 and not compatibility['mismatches'], 'exact original68 and8 contexts retained')
    for name, row in manifest['files'].items():
        data = (original_dir / name).read_bytes()
        compared = compatibility['comparisons'][name]
        need(HASH(data) == row['sha256'] == compared['expected_original_sha256'] == compared['observed_after_minimum_sha256'] and len(data) == row['bytes'] == compared['expected_original_bytes'] == compared['observed_after_minimum_bytes'] and compared['byte_equal'], 'original retained bytes and completed equality:' + name)
    need(all(pins[p] == compatibility['all_actual_source_pin_bytes_before_after_exact'][p] for p in ('src/trader/risk/engine.py', 'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py')), 'original68 comparator source3 still exact after fixture-only test fix')
    after = {p: SHA(ROOT / p) for p in pins}
    memory_after = {p: SHA(Path(p)) for p in memory_before}
    after_paths = set(filter(None, git('ls-files', '-z').decode().split('\0')))
    need(before == after == pins and paths == after_paths == set(pins), 'all967 paths and bytes exact AFTER')
    need(memory_before == memory_after == freeze['shared_memory_pins'], 'same existing memory2 exact AFTER')
    need(git('rev-parse', 'HEAD').decode().strip() == git('rev-parse', 'origin/main').decode().strip() == head and git('status', '--porcelain').decode().strip() == status, 'published clean HEAD/origin unchanged AFTER')
    need(SHA(FREEZE) == FREEZE_SHA and FREEZE.stat().st_mtime_ns == observation['freeze_last_write_ns'], 'launch freeze exact AFTER')
    acceptance = summary['verdict'] == 'GREEN' and not summary['findings'] and not ERRORS
    result = {'schema': 'same-r11-stagea-minimum-independent-completed-fullgate-raw-source-audit-v1', 'reviewer': '/root/r11_feasibility', 'scope': 'Stdlib raw/JSON/hash/AST and read-only git; no product import/test execution/source write/ledger waiver.', 'run': str(RUN), 'head': head, 'origin': origin, 'source_freeze_sha256': FREEZE_SHA, 'source967_paths_and_bytes_exact_before_after': before == after == pins and paths == after_paths == set(pins), 'same_existing_memory2_exact_before_after': memory_before == memory_after == freeze['shared_memory_pins'], 'preterminal_observation_sha256': OBSERVATION_SHA, 'host_terminal_receipt_sha256': SHA(host_path), 'chronology_software_UTC_minus_freeze_mtime_ns': chronology, 'chronology_boundary': 'Software pre-snapshot UTC versus independent freeze mtime under same-host UTC assumption; synchronous host driver inspected, no independent Docker daemon/process telemetry claimed.', 'prior_full0006_changed_paths': changed, 'new_paths_since_full0006': sorted(set(pins) - set(old_pins)), 'focused3100_to_whole_changed_paths': focus_delta, 'actual_case_counts_and_exemptions': cases, 'independent_count': {'accepted_original': 23992, 'StageA47_minus26': 21, 'loopback3_minus1': 2, 'minimum': 56, 'expected_each_leg': 24071}, 'raw_sha256': raw_hashes, 'pytest': per_leg, 'tools': tools, 'original_ledger_sha256': HASH(ledger_bytes), 'ledger_git_local_newline_only': ledger_bytes.replace(b'\r\n', b'\n') == git_ledger, 'prior_full0006_raw_retained': True, 'focused3100_raw_retained': True, 'minimum_original68_raw_retained_no_rerun': True, 'snapshot_extra_ignored_bytes_not_claimed': True, 'gate_verdict': summary['verdict'], 'gate_findings': summary['findings'], 'audit_errors': ERRORS, 'evidence_consistent': not ERRORS, 'acceptance_eligible': acceptance, 'boundary': 'Combined StageA configured source and historical minimum-feasibility slice only. No full RiskGate/evaluate/recheck/69/18P/native ENTRY/nonflat account/durable orders/protection or whole R11 acceptance.'}
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'receipt': str(output), 'sha256': SHA(output), 'gate_verdict': summary['verdict'], 'acceptance_eligible': acceptance, 'audit_errors': ERRORS, 'source967_same2_exact': result['source967_paths_and_bytes_exact_before_after'] and result['same_existing_memory2_exact_before_after']}))


if __name__ == '__main__':
    main()
