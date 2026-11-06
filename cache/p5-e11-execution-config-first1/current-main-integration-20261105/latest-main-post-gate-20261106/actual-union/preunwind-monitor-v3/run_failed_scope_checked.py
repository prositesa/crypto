"""Fixed A2/B1 diagnostic only. Never upgrades either original whole-gate RED."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import stat
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
TARGET = ROOT / '.cache/p6-full-closure/fixture-diag-95-127-monitor-v3'
BASE = ROOT / '.cache/p6-full-closure/p5-financial-async-owner-20261104/split-goals/financial-facade-v2/actual-integration-20261106/P5-FACADE-FULL-CURRENT'
HEAD = '1356c8a941ca00a54945804ec3d42e103b6e01e9'
OVERLAYS = [{'path': 'scripts/uid_writer_monitor.py', 'sha256': '8c259949aed73e6d4bbdc0ec0842e0f62aec3f7f7d50f2115f0cd5207438f6e6'}, {'path': 'scripts/uid_writer_monitor_core.py', 'sha256': 'f6cf32642c6e84f428c83feca3254af78738a1f58a976f0647b95d887d053d42'}]
IMAGE = 'trader-linux-test:c4c2f8cdce5c'
COMPOSED_MANIFEST = 'b5c44c150eb1cff127dab0fc51e268171c38de33082088388ffb264dd1a6782d'
COMPOSED_ZIP = '57311254516cd6e53a01e51ec8f7d8af8d7f0f3f0fed3c226dce169abe9b301a'
IMAGE_ID = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
FUNCTION = 'test_held_real_writer_keeps_one_original_job_after_caller_leaves_and_drains_before_release'
PARAMETER_ID = '25-10000-deadline-fill'
NODES = {
    'A': [
        'tests/unit/execution/test_native_oms_outcome.py::test_foreign_actual_writer_cannot_publish_prepared_native_order_outcome',
        'tests/unit/service/test_retained_job.py::' + FUNCTION + '[' + PARAMETER_ID + ']',
    ],
    'B': [
        'tests/unit/execution/test_native_oms_outcome.py::test_aggregate_terminal_cumulative_cannot_create_an_unwitnessed_fill',
    ],
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def literal(node):
    """Closed constants/list/tuple only. No eval, test imports, expressions or ids callback."""
    if isinstance(node, ast.Constant) and type(node.value) in (str, int):
        return node.value
    assert isinstance(node, (ast.List, ast.Tuple))
    result = [literal(item) for item in node.elts]
    return tuple(result) if isinstance(node, ast.Tuple) else result


def preflight(source, nodes):
    assert nodes in (NODES['A'], NODES['B'])
    for selector in nodes:
        path, function = selector.split('::')
        tree = ast.parse((source / path).read_text(encoding='utf-8'))
        name = function.split('[', 1)[0]
        found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
        assert len(found) == 1
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
                names = literal(node.args[0])
                names = names.replace(' ', '').split(',') if isinstance(names, str) else names
                assert 'request' not in names
        if '[' in function:
            assert path == 'tests/unit/service/test_retained_job.py'
            assert name == FUNCTION and function == FUNCTION + '[' + PARAMETER_ID + ']'
            assert sha(source / path) == 'b5bcf26016619fbf74ca573d76c45940aa47e85f5e8b1afe7799a90d18fb6c1f'
            decorators = found[0].decorator_list
            assert len(decorators) == 3
            values = {}
            for decorator in decorators:
                assert isinstance(decorator, ast.Call) and not decorator.keywords
                assert len(decorator.args) == 2
                assert isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize'
                names = literal(decorator.args[0])
                names = (names,) if isinstance(names, str) else names
                assert names not in values
                values[names] = literal(decorator.args[1])
            assert values == {
                ('action',): ['fill', 'outcome'], ('stop',): ['deadline', 'cancel'],
                ('report_ms', 'deadline_ms'): [(25, 10000), (40000, 25)],
            }
            assert str(values[('report_ms', 'deadline_ms')][0][0]) + '-' + str(values[('report_ms', 'deadline_ms')][0][1]) + '-' + values[('stop',)][0] + '-' + values[('action',)][0] == PARAMETER_ID


def main():
    assert sys.argv[1:] in (['A'], ['B'])
    leg = sys.argv[1]
    label = 'P5-FIXTURE-MONITOR-' + leg + '-1356C-V3'
    source = TARGET / 'source'
    manifest_path = TARGET / 'manifest.json'
    manifest_pin = sha(manifest_path)
    assert manifest_pin == COMPOSED_MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    assert manifest['base_head'] == manifest['head'] == HEAD
    assert manifest['archive_sha256'] == COMPOSED_ZIP
    assert manifest['base_archive_sha256'] == 'c451e29f5036d89a996dc33079d649090658ce3b2a2fb2c789051f52448f2411'
    assert manifest['base_manifest_sha256'] == '3d0196047a4ea9f0ffbfb5df53db9b6b3e6a2fb793ee5398f7a91692f7c71be1'
    assert manifest['all_git_blobs_match'] is False and manifest['base_all_git_blobs_match'] is True
    assert manifest['file_count'] == 2113 and manifest['base_file_count'] == 2111
    assert manifest['overlays'] == OVERLAYS

    def identities():
        bad = [name for name, digest in manifest['files'].items()
               if not (source / name).exists() or not stat.S_ISREG((source / name).lstat().st_mode) or sha(source / name) != digest]
        if sha(TARGET / 'frozen.zip') != manifest['archive_sha256']:
            bad.append('COMPOSED_ZIP')
        if sha(manifest_path) != manifest_pin:
            bad.append('MANIFEST')
        if sha(BASE / 'frozen.zip') != manifest['base_archive_sha256']:
            bad.append('ORIGINAL_BASE_ZIP')
        if sha(BASE / 'manifest.json') != manifest['base_manifest_sha256']:
            bad.append('ORIGINAL_BASE_MANIFEST')
        base_map = json.loads((BASE / 'manifest.json').read_text(encoding='utf-8'))['files']
        bad.extend('BASE_PHYSICAL:' + name for name, pin in base_map.items()
                   if not (BASE / 'source' / name).is_file() or sha(BASE / 'source' / name) != pin)
        return bad

    before = identities()
    assert not before, before
    assert all(sha(source / row['path']) == row['sha256'] for row in OVERLAYS)
    preflight(source, NODES[leg])
    own_filter = 'label=trader.linux-gate.label=' + label
    containers_before = subprocess.check_output(['docker', 'ps', '-aq', '--filter', own_filter], encoding='utf-8').splitlines()
    assert containers_before == [], 'never duplicate an owned diagnostic job'
    image_before = subprocess.check_output(['docker', 'image', 'inspect', IMAGE, '--format', '{{.Id}}'], encoding='utf-8').strip()
    assert image_before == IMAGE_ID
    log = TARGET / (label + '.log')
    result_path = TARGET / (label + '-result.json')
    assert not log.exists() and not result_path.exists()
    assert not (source / '.cache/linux-gate' / label).exists()
    command = [sys.executable, '-I', '-B', str(source / 'scripts/linux_gate.py'),
               'pytest', '--leg', leg, '--label', label, '--',
               '-p', 'scripts.uid_writer_monitor', *NODES[leg]]
    result = {'state': 'RUNNING_DIAGNOSTIC_UNQUALIFIED', 'command': command,
              'base_head': HEAD, 'all_git_blobs_match': False, 'file_count': 2113,
              'before': before, 'image_before': image_before,
              'literal_AST_preflight': True, 'reserved_request_absent': True}
    result_path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    with log.open('w', encoding='utf-8', newline='\n') as stream:
        completed = subprocess.run(command, cwd=source, stdout=stream, stderr=subprocess.STDOUT)
    after = identities()
    image_after = subprocess.check_output(['docker', 'image', 'inspect', IMAGE, '--format', '{{.Id}}'], encoding='utf-8').strip()
    summaries = sorted((source / '.cache/linux-gate' / label).glob('run-*/summary.json'))
    summary = json.loads(summaries[-1].read_text(encoding='utf-8')) if summaries else {}
    report = summary.get('steps', {}).get('pytest-' + leg, {}).get('report', {})
    outcomes = report.get('outcomes', {})
    lines = [line.removeprefix('WRITER-PREUNWIND-DIAGNOSTIC ') for line in log.read_text(encoding='utf-8').splitlines() if line.startswith('WRITER-PREUNWIND-DIAGNOSTIC ')]
    try:
        observations = [json.loads(line) for line in lines] if len(lines) == len(NODES[leg]) else None
    except json.JSONDecodeError:
        observations = None
    containers_after = subprocess.check_output(['docker', 'ps', '-aq', '--filter', own_filter], encoding='utf-8').splitlines()
    source_held = not after and image_before == image_after == IMAGE_ID
    cleanup_held = containers_after == []
    expected_exit = 1 if outcomes.get('failed') else 0
    collected = (summary.get('machine') == 'x86_64' and summary.get('python') == '3.14.8'
                 and summary.get('steps', {}).get('snapshot', {}).get('files') == 2113
                 and summary.get('steps', {}).get('snapshot', {}).get('skipped') == 0
                 and set(summary.get('steps', {})) == {'snapshot', 'install', 'pytest-' + leg}
                 and summary['steps']['snapshot'].get('exit') == 0
                 and summary['steps']['install'].get('exit') == 0
                 and type(summary['steps']['pytest-' + leg].get('exit')) is int
                 and summary['steps']['pytest-' + leg]['exit'] == expected_exit
                 and set(outcomes) <= {'passed', 'failed'}
                 and all(type(count) is int and count >= 0 for count in outcomes.values())
                 and sum(outcomes.values()) == len(NODES[leg])
                 and report.get('deselected') == 0 and report.get('skips') == {}
                 and type(report.get('exit_status')) is int
                 and report['exit_status'] == completed.returncode == expected_exit
                 and summary.get('verdict') == ('RED' if expected_exit else 'GREEN')
                 and isinstance(report.get('failures'), list)
                 and len(report['failures']) == outcomes.get('failed', 0)
                 and all(row.get('id') in NODES[leg] for row in report['failures'])
                 and isinstance(observations, list)
                 and [row.get('nodeid') for row in observations] == NODES[leg]
                 and all(row.get('format') == 'writer-preunwind-monitor.v2'
                         and row.get('classification') in {
                             'FAILED_CONTEXT_UNKNOWN', 'FAILED_CONTEXT_OBSERVED',
                             'NONREPRODUCTION_CONTEXT_UNKNOWN'}
                         and row.get('observation', {}).get('status') == 'DIAGNOSTIC_UNQUALIFIED'
                         for row in observations))
    result.update(state='DIAGNOSTIC_UNQUALIFIED', exit=completed.returncode, after=after,
                  source_image_held=source_held, selected_scope_collected=collected,
                  own_containers_before=containers_before, own_containers_after=containers_after,
                  cleanup_held=cleanup_held,
                  image_after=image_after, summary=summary, observations=observations,
                  log_sha256=sha(log), original_whole_gates_remain='RED',
                  interpretation='NONREPRODUCTION_CONTEXT_UNKNOWN' if collected and not outcomes.get('failed') else 'OBSERVATIONS_ONLY_NO_CAUSE_OR_ACCEPTANCE')
    result_path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result), flush=True)
    # Never turn observed test failure into a passing diagnostic/product gate.
    return completed.returncode if source_held and collected and cleanup_held else 1


if __name__ == '__main__':
    raise SystemExit(main())
