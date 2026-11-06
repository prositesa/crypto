"""One fixed official installed-role invocation. No args, retry or cleanup API.

Caller evidence only. Root/native authority comes exclusively from the existing
closed official Gate's target check, original flock and native owned case.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

CANONICAL = Path('C:/Users/NSDAA/CRYPTO')
BASE = CANONICAL / '.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
HERE = Path(__file__).resolve().parent
CONTEXT = CANONICAL / '.claude/worktrees/p6-arm-installed-role-frozen-031e'
WORK = CANONICAL / '.claude/worktrees/p6-role-host-artifact-reader'
FROZEN = BASE / 'windows-host-artifact-capture-20261106/FROZEN-ADBD53287'
PACKET = BASE / 'packet-arm-current-v2'
HEAD = 'adbd532870e8fbaf88617b1a6ae45f988c8f63e9'
ZIP_SHA = '34cf2c21bd24b625daf9f96935bbc88e2c52a1a8d827b33c4be93eb9893ea0a9'
PACKET_SHA = '69aa28db262e5fad34597d0e25b86857c45debaf7ed88fa808f0bd7481562108'
LABEL = 'P6-ROLE-INSTALLED-ADBD-ARM'
ORDINARY = 'P6-ROLE-CURRENT19-ADBD-ARM'
CONTROL = 'sbox-installed-role'
EXPECTED_ORDINARY_SELECTORS = ['tests/unit/scaffold/test_linux_gate_router.py::test_captured_distribution_ignores_valid_stale_timestamp_pyc', 'tests/unit/scaffold/test_linux_gate_router.py::test_captured_distribution_never_reopens_helper_paths', 'tests/unit/scaffold/test_linux_gate_router.py::test_captured_helper_restores_exact_prior_module_even_on_execution_failure', 'tests/unit/scaffold/test_linux_gate_router.py::test_captured_helper_refuses_unowned_import_closure', 'tests/unit/scaffold/test_linux_gate_router.py::test_captured_helper_restores_absence_or_negative_import_cache', 'tests/unit/scaffold/test_linux_gate_router.py::test_current_courier_provenance_separates_retained_dependencies_from_current_source', 'tests/unit/scaffold/test_linux_gate_router.py::test_host_reader_executes_captured_b10_with_closed_project_dependencies', 'tests/unit/scaffold/test_linux_gate_router.py::test_host_reader_keeps_native_windows_metadata_change_detection', 'tests/unit/scaffold/test_linux_gate_router.py::test_host_reader_preserves_native_metadata_and_link_refusals', 'tests/unit/scaffold/test_linux_gate_router.py::test_host_reader_refuses_unowned_project_imports', 'tests/unit/scaffold/test_linux_gate_router.py::test_host_reader_rejects_git_head_change_before_return']
EXPECTED_SCRIPTS = {
    'linux_gate.py': '40dcfa39c9cb892644499796711bcdc65f56dadf88cea3a8fe9203cc6370cb79',
    'linux_si9_root_control.py': '79dea92e8e31fd90c92ea4344d7858909805867b14257bca01be56ce5a708cba',
}


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=CONTEXT).strip()


def source_state():
    require(git('rev-parse', 'HEAD').decode('ascii') == HEAD, 'wrong native verification HEAD')
    common = Path(git('rev-parse', '--path-format=absolute', '--git-common-dir').decode('utf-8'))
    require(common.resolve() == (CANONICAL / '.git').resolve(), 'foreign Git context')
    require(not git('status', '--porcelain', '-uno'), 'tracked source is not clean')
    registered = subprocess.check_output(['git', 'worktree', 'list', '--porcelain'],
                                         cwd=CANONICAL, encoding='utf-8')
    block = next((part for part in registered.split('\n\n')
                  if part.splitlines() and Path(part.splitlines()[0][9:]).resolve() == CONTEXT.resolve()), '')
    require(('HEAD ' + HEAD) in block and '\ndetached' in block, 'not the genuine detached context')
    manifest = json.loads((FROZEN / 'manifest.json').read_text(encoding='utf-8'))
    require(manifest['head'] == HEAD and manifest['file_count'] == 2380
            and manifest['all_git_blobs_match'] is True, 'wrong full Git basis')
    require(sha(FROZEN / 'frozen.zip') == ZIP_SHA == manifest['archive_sha256'], 'ZIP changed')
    expected = manifest['files']
    entries = [p for p in CONTEXT.rglob('*') if p.relative_to(CONTEXT).parts[0] != '.git']
    require(all(not p.is_symlink() and not p.is_junction() for p in entries),
            'verification context has a redirected entry')
    actual = {p.relative_to(CONTEXT).as_posix() for p in entries
              if p.is_file() and p.relative_to(CONTEXT).parts[0] != '.git'}
    require(actual == set(expected), 'verification context is not pristine; preserve extra evidence')
    for name, digest in expected.items():
        path = CONTEXT / name
        require(not path.is_symlink() and sha(path) == digest, 'physical source differs: ' + name)
        require(sha(FROZEN / 'source' / name) == digest, 'frozen source differs: ' + name)
    return {'head': HEAD, 'index_sha256': hashlib.sha256(git('ls-files', '--stage', '-z')).hexdigest(),
            'archive_sha256': ZIP_SHA, 'files': len(expected), 'physical_files': expected}


def packet_state():
    raw = (PACKET / 'ARTIFACT_PACKET.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PACKET_SHA, 'wrong artifact metadata')
    record = json.loads(raw)
    require(record['format'] == 'trader.sbox-role-artifacts.v2'
            and record['source_head'] == HEAD and record['source_zip_sha256'] == ZIP_SHA,
            'artifact source binding differs')
    require(len(record['inputs']) == 164 and len(record['files']) == 7,
            'wrong actual retained input/payload cohort')
    result = {}
    for name, row in record['files'].items():
        require(Path(name).name == name and '/' not in name and '\\' not in name, 'foreign artifact leaf')
        path = PACKET / name
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not path.is_symlink(),
                'artifact native link/type refused')
        require(info.st_size == row['size'] and sha(path) == row['sha256'], 'artifact changed')
        result[name] = row
    return {'metadata_sha256': PACKET_SHA, 'files': result, 'input_files': record['inputs']}


def ordinary_prerequisite():
    receipt = FROZEN / (ORDINARY + '-result.json')
    require(receipt.is_file(), 'current ordinary19 has no terminal receipt')
    result = json.loads(receipt.read_text(encoding='utf-8'))
    require(result.get('selectors') == EXPECTED_ORDINARY_SELECTORS
            and result.get('literal_AST_preflight') is True, 'ordinary selection differs')
    ordinary_log = FROZEN / (ORDINARY + '.log')
    require(sha(ordinary_log) == result['log_sha256'], 'ordinary raw log changed')
    require(result['head'] == HEAD and result['exit'] == 0
            and result['source_archive_identity_held_before_after'] is True,
            'current ordinary19 is not source-qualified')
    summaries = sorted((WORK / '.cache/linux-gate' / ORDINARY).glob('run-*/summary.json'))
    require(len(summaries) == 1, 'ordinary19 summary identity is not unique')
    summary = json.loads(summaries[0].read_text(encoding='utf-8'))
    require(summary.get('verdict') == 'GREEN' and summary.get('complete') is True
            and summary.get('findings') == [] and summary.get('machine') == 'aarch64'
            and summary.get('python') == '3.14.8' and summary['router']['removed'] is True,
            'current ordinary19 native/retirement facts failed')
    job = summary.get('job', {})
    require(job.get('mode') == 'pytest' and job.get('leg') == 'A'
            and job.get('args') == EXPECTED_ORDINARY_SELECTORS
            and not job.get('root_control'), 'ordinary route differs')
    report = summary['steps']['pytest-A']['report']
    require(report.get('outcomes') == {'passed': 19} and report.get('exit_status') == 0
            and report.get('deselected') == 0 and report.get('failures') == []
            and report.get('skips') == {}, 'current ordinary19 is not strict19PASS')
    require(summary['pack']['files'] == 2379 and summary['pack']['skipped'] == 0
            and summary['pack']['refused'] == {'secret name': 1}, 'ordinary pack differs')
    return {'result_sha256': sha(receipt), 'summary_sha256': sha(summaries[0]),
            'native_passed': 19, 'removed': True, 'source_head': HEAD}


def parser_proof():
    raw = (CONTEXT / 'scripts/linux_gate.py').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == EXPECTED_SCRIPTS['linux_gate.py'], 'Gate pin changed')
    tree = ast.parse(raw.decode('utf-8'))
    parser = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_parser')
    options = [n for n in ast.walk(parser) if isinstance(n, ast.Call)
               and isinstance(n.func, ast.Attribute) and n.func.attr == 'add_argument'
               and n.args and isinstance(n.args[0], ast.Constant)
               and n.args[0].value == '--root-control']
    require(len(options) == 1, 'closed parser option not unique')
    choices = next(k.value for k in options[0].keywords if k.arg == 'choices')
    require(ast.literal_eval(choices) == ('si9-fd3', CONTROL), 'closed parser grammar changed')
    return [sys.executable, '-I', str(CONTEXT / 'scripts/linux_gate.py'),
            'router-pytest', '--leg', 'A', '--label', LABEL, '--root-control', CONTROL]


def result_findings(summary):
    problems = []
    def expect(value, message):
        if not value:
            problems.append(message)
    expect(summary.get('verdict') == 'GREEN' and summary.get('findings') == [], 'official judge not GREEN')
    expect(summary.get('qualification') == 'INSTALLED_ARM_MAINTENANCE_COMPONENT_ONLY', 'wrong qualification')
    expect(summary.get('namespace_removed') is True and summary.get('complete') is True, 'retirement incomplete')
    expect(summary.get('pytest_leg_accepted') is False and summary.get('phase_accepted') is False,
           'false pytest/phase claim')
    expect(summary.get('root_control_source') == EXPECTED_SCRIPTS, 'native script pins changed')
    steps = summary.get('steps', {})
    expect(set(steps) == {'snapshot', 'root-control', 'snapshot-after'}, 'wrong own report steps')
    expect(all(type(s.get('exit')) is int and s.get('exit') == 0 for s in steps.values()), 'native step failed')
    report = summary.get('root_control', {})
    expect(report.get('case') == CONTROL and report.get('machine') == 'aarch64'
           and report.get('python_version') == '3.14.8', 'wrong native runtime')
    expect(report.get('root_uid') == [0, 0, 0] and report.get('root_gid') == [0, 0, 0]
           and type(report.get('root_pid')) is int and report['root_pid'] > 0, 'no native Root evidence')
    expect(report.get('source_head') == HEAD and report.get('source_files') == 2379
           and report.get('package_files') == 161 and report.get('payload_files') == 7, 'wrong native source cohort')
    expect(report.get('oracle_assertions') == 18 and report.get('oracle_wait_status') == 0
           and report.get('cleanup') == 'COMPLETE' and report.get('source_before_after_held') is True,
           'native oracle/cleanup evidence failed')
    expect(report.get('runtime_fixture_precreated') is True
           and report.get('product_runtime_creation_accepted') is False
           and report.get('slot_or_initialization_accepted') is False
           and report.get('final_arm_image_accepted') is False, 'component scope widened')
    pack = summary.get('pack', {})
    expect(pack.get('files') == 2379 and pack.get('skipped') == 0
           and pack.get('refused') == {'secret name': 1}, 'execution pack changed')
    return problems


def main():
    require(len(sys.argv) == 1, 'this fixed wrapper accepts no caller args')
    before = source_state()
    artifacts = packet_state()
    ordinary = ordinary_prerequisite()
    command = parser_proof()
    log = HERE / (LABEL + '.log')
    require(not log.exists(), 'never overwrite native evidence')
    require(not (CANONICAL / '.cache/linux-gate' / LABEL).exists(),
            'native label already has evidence; never repeat/adopt it')
    # ONE owned attempt only. This is a local replay fence, not Root authority.
    fd = os.open(HERE / 'ATTEMPT_STARTED.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump({'head': HEAD, 'packet_sha256': PACKET_SHA, 'command': command,
                   'ordinary': ordinary, 'scope': 'ONE fixed component attempt; no retry'}, stream, indent=2)
    state = {'state': 'RUNNING', 'source': before, 'packet': artifacts, 'ordinary': ordinary,
             'command': command, 'phase_accepted': False, 'image_accepted': False}
    (HERE / 'RUNNING.json').write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
    errors = []
    native_exit = None
    try:
        with log.open('w', encoding='utf-8', newline='\n') as stream:
            native_exit = subprocess.run(command, cwd=CONTEXT, stdout=stream,
                                         stderr=subprocess.STDOUT, check=False).returncode
    except OSError as error:
        errors.append('caller command: ' + type(error).__name__)
    # Every independent post-guard is attempted, even when another fails.
    # Never signal, retry, delete, sweep or reinterpret an unknown native result.
    after = None
    packet_after = None
    summary = {}
    summaries = []
    try:
        after = source_state()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        errors.append('source postguard: ' + type(error).__name__)
    try:
        packet_after = packet_state()
    except (OSError, RuntimeError, ValueError) as error:
        errors.append('packet postguard: ' + type(error).__name__)
    try:
        summaries = sorted((CANONICAL / '.cache/linux-gate' / LABEL).glob('run-*/summary.json'))
        if len(summaries) == 1:
            summary = json.loads(summaries[0].read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        errors.append('summary capture: ' + type(error).__name__)
    findings = result_findings(summary) if summary else ['missing/ambiguous official own summary']
    findings.extend(errors)
    if before != after or artifacts != packet_after:
        findings.append('caller source/index/archive/packet changed')
    if native_exit != 0:
        findings.append('official native command returned nonzero or was not started')
    outcome = {'state': 'QUALIFIED_INSTALLED_ARM_COMPONENT_ONLY' if not findings else 'RED_OR_HELD',
               'exit': native_exit, 'findings': findings, 'source_before': before, 'source_after': after,
               'packet_before': artifacts, 'packet_after': packet_after, 'ordinary': ordinary,
               'summary': summary, 'summary_path': str(summaries[0]) if len(summaries) == 1 else None,
               'log_sha256': sha(log), 'phase_accepted': False, 'image_accepted': False,
               'init_or_slot_accepted': False}
    (HERE / 'RESULT.json').write_text(json.dumps(outcome, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: outcome[k] for k in ('state', 'exit', 'findings', 'log_sha256')}), flush=True)
    return 0 if not findings else 1


if __name__ == '__main__':
    raise SystemExit(main())
