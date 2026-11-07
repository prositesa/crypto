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
CONTEXT = CANONICAL / '.claude/worktrees/p6-arm-installed-role'
WORK = CONTEXT
FROZEN = BASE / 'native-namespace-source-remedy-20261107/frozen-current-56dc'
ORDINARY_FROZEN = BASE / 'native-namespace-source-remedy-20261107/original-runner-frozen-859dd'
ORDINARY_HEAD = '859dd2cfff3fb5925b99cfb1a58686af33fd8a19'
PACKET = BASE / 'packet-arm-namespace-current-v1'
HEAD = '56dc0bb0edeed822e3e54732cf77e7acbd966e71'
ZIP_SHA = '07c1c16877c34d90fffa6fa410e28ea6c2040dae984a13e412ee5d1892d66f68'
PACKET_SHA = '97231f20b2e98ff9adade9e2c737293b5beaac1980aaa5e9ff3bee72dab00dc8'
LABEL = 'P6-ROLE-CENSUS-56DC-ARM'
ORDINARY = 'P6-NAMESPACE-AFFECTED35-859DD-ARM'
CONTROL = 'sbox-installed-role'
EXPECTED_ORDINARY_SELECTORS = ['tests/unit/scaffold/test_root_namespace_view.py::test_data_observed_view_contains_actual_pairs_and_offsets', 'tests/unit/scaffold/test_root_namespace_view.py::test_all_three_lstat_absent_is_only_unavailable_interface_data', 'tests/unit/scaffold/test_root_namespace_view.py::test_partial_time_interfaces_refuse_without_success', 'tests/unit/scaffold/test_root_namespace_view.py::test_permission_denial_never_becomes_absence', 'tests/unit/scaffold/test_root_namespace_view.py::test_named_target_replacement_refuses', 'tests/unit/scaffold/test_root_namespace_view.py::test_malformed_offsets_refuse', 'tests/unit/scaffold/test_root_namespace_view.py::test_wrong_native_filesystem_refuses', 'tests/unit/scaffold/test_root_namespace_view.py::test_retirement_error_attempts_all_descriptors_and_never_returns_view', 'tests/unit/scaffold/test_root_namespace_view.py::test_actual_native_self_view_is_metadata_not_root_authority', 'tests/unit/scaffold/test_root_namespace_view.py::test_missing_mandatory_namespace_never_returns_partial_view', 'tests/unit/scaffold/test_root_namespace_view.py::test_distinct_time_and_children_namespaces_refuse', 'tests/unit/scaffold/test_root_namespace_view.py::test_trusted_couriers_and_candidate_share_exact_fixed_observer', 'tests/unit/scaffold/test_linux_gate_router.py::test_installed_role_staging_command_never_executes_uploaded_or_uid_cached_source', 'tests/unit/scaffold/test_linux_gate_router.py::test_installed_role_initial_unpack_is_hash_bound_before_fixed_exec', 'tests/unit/scaffold/test_linux_gate_router.py::test_installed_role_cleanup_command_has_only_closed_native_identity_inputs']
EXPECTED_SCRIPTS = {
    'linux_gate.py': '4c7931aea59a92c75abce25cd63936500bb6d9e382c1b09064429d70bcb6e765',
    'linux_si9_root_control.py': '9911ab69801d453fd330f0674c2a3a802251a1cf603689b7f0d30b2ce683043a',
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
    require(not git('status', '--porcelain'), 'source is not clean')
    registered = subprocess.check_output(['git', 'worktree', 'list', '--porcelain'],
                                         cwd=CANONICAL, encoding='utf-8')
    block = next((part for part in registered.split('\n\n')
                  if part.splitlines() and Path(part.splitlines()[0][9:]).resolve() == CONTEXT.resolve()), '')
    require(('HEAD ' + HEAD) in block and
            'branch refs/heads/codex/p6-arm-installed-role-control' in block,
            'not the claimed genuine source worktree')
    manifest = json.loads((FROZEN / 'manifest.json').read_text(encoding='utf-8'))
    require(manifest['head'] == HEAD and manifest['file_count'] == 2410
            and manifest['all_git_blobs_match'] is True, 'wrong full Git basis')
    require(sha(FROZEN / 'frozen.zip') == ZIP_SHA == manifest['archive_sha256'], 'ZIP changed')
    expected = manifest['files']
    # Same original snapshot-pruned metadata directories; never treated as source.
    pruned = {'.git', '.venv', '.cache', '_wf', '.pytest_cache', '.hypothesis',
              '.import_linter_cache', '__pycache__', '.mypy_cache', '.ruff_cache'}
    actual = set()
    for parent, directories, files in os.walk(CONTEXT, followlinks=False):
        kept = []
        for name in directories:
            path = Path(parent) / name
            if name in pruned:
                continue
            require(not path.is_symlink() and not path.is_junction(), 'redirected source directory')
            kept.append(name)
        directories[:] = kept
        for name in files:
            path = Path(parent) / name
            relative = path.relative_to(CONTEXT).as_posix()
            if relative == '.git':
                continue
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    and not path.is_symlink(), 'redirected or linked source file')
            actual.add(relative)
    require(actual == set(expected), 'verification source set differs')
    for name, digest in expected.items():
        path = CONTEXT / name
        require(sha(path) == digest, 'physical source differs: ' + name)
        frozen = FROZEN / 'source' / name
        info = frozen.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not frozen.is_symlink()
                and sha(frozen) == digest, 'frozen source differs: ' + name)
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
    receipt = ORDINARY_FROZEN / (ORDINARY + '-router-result.json')
    result = json.loads(receipt.read_text(encoding='utf-8'))
    require(result['head'] == ORDINARY_HEAD and result['exit'] == 0 and result['after'] == [],
            'ordinary35 original source guard failed')
    raw_log = ORDINARY_FROZEN / (ORDINARY + '-router.log')
    require(sha(raw_log) == result['log_sha256'], 'ordinary35 raw log changed')
    summary_path = WORK / '.cache/linux-gate' / ORDINARY / 'run-0001/summary.json'
    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    require(summary == result['summary'], 'ordinary35 host receipt differs')
    require(summary.get('verdict') == 'GREEN' and summary.get('complete') is True
            and summary.get('findings') == [] and summary.get('machine') == 'aarch64'
            and summary.get('python') == '3.14.8' and summary['router']['removed'] is True,
            'ordinary35 native/retirement facts failed')
    require(summary['job']['mode'] == 'pytest' and summary['job']['leg'] == 'B'
            and summary['job']['args'] == EXPECTED_ORDINARY_SELECTORS,
            'ordinary35 closed selection differs')
    report = summary['steps']['pytest-B']['report']
    require(report['outcomes'] == {'passed': 35} and report['exit_status'] == 0
            and report['deselected'] == 0 and report['failures'] == [] and report['skips'] == {},
            'ordinary35 is not strict35PASS')
    require(summary['pack']['files'] == 2408 and summary['pack']['skipped'] == 0
            and summary['pack']['refused'] == {'secret name': 1}, 'ordinary projection differs')
    # Historical raw false is preserved. This coordination prerequisite cannot
    # supply native authority; the original Root case still authenticates itself.
    disposition = HERE / 'ROOT_ARM35_DISPOSITION.json'
    require(sha(disposition) == 'a8a54a6ac866db27528829cbc0e2f6e39008210f6de5101c629f5529a0d5e408',
            'external source-projection disposition not frozen; execution HELD')
    relation = HERE / 'ROOT_CURRENT_SOURCE_RELATION.json'
    require(sha(relation) == '17c87b9bed92c41362c79f463d68ace3b9ae50ee299422a286354e4ef7354cae',
            'current source relation to old native35 is not frozen')
    return {'historical_25242_source_relation_sha256': sha(relation),
            'historical_relation_head': '25242376052d3adaa63b7fa4918c9b5525645a02', 'result_sha256': sha(receipt), 'summary_sha256': sha(summary_path),
            'native_passed': 35, 'removed': True, 'source_head': ORDINARY_HEAD,
            'raw_wrapper_qualified': result['qualified'],
            'external_disposition_sha256': sha(disposition)}






def census_prerequisite():
    require(sha(HERE / 'ROOT_COHERENT_SOURCE_REVIEW_56DC.json') ==
            '424035a7ede4d0333777595e39c8b4636be1d91ccee32f27226a2648b78402b4',
            'actual current56 source/packet relation changed')
    pins = {'ROOT_CENSUS_SOURCE_REVIEW.json': '5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a', 'X86_ORDINARY9_RESULT.json': 'c5a01a320be1bbfbc1d5d94301b309a6be97d9c5f01ef38d430cfa9d3e359f37', 'ARM_ORDINARY9_RESULT.json': 'ebea9a865a2a36698433a782267a7419fae241644d252c22acb62646520453c8'}
    for name, digest in pins.items():
        require(sha(HERE / name) == digest, 'census evidence changed')
    x86 = json.loads((HERE / 'X86_ORDINARY9_RESULT.json').read_text(encoding='utf-8'))
    arm = json.loads((HERE / 'ARM_ORDINARY9_RESULT.json').read_text(encoding='utf-8'))
    require(x86['qualified'] is True and x86['exit'] == 0 and x86['after'] == [], 'x86 census9 unqualified')
    require(arm['exit'] == 0 and arm['findings'] == [] and arm['source_before'] == arm['source_after']
            and arm['projection_before'] == arm['projection_after'], 'ARM census9 unqualified')
    for result, leg, platform in [(x86, 'A', 'x86_64'), (arm, 'B', 'aarch64')]:
        summary = result['summary']
        require(summary['machine'] == platform and summary['python'] == '3.14.8'
                and summary['verdict'] == 'GREEN', 'census platform judgement failed')
        report = summary['steps']['pytest-' + leg]['report']
        require(report['outcomes'] == {'passed': 9} and report['deselected'] == 0
                and report['failures'] == [] and report['skips'] == {}, 'census scope not exact9')
    require(arm['summary']['router']['removed'] is True, 'ARM census own run not removed')
    for prior in (x86['head'], arm['source_before']['head']):
        require(git('diff', '--name-only', prior, HEAD).decode('utf-8').splitlines() == ['docs/HANDOFF.md'],
                'census source inputs changed beyond coordination')
    review = json.loads((HERE / 'ROOT_CENSUS_SOURCE_REVIEW.json').read_text(encoding='utf-8'))
    require(review['source_sha256'] == EXPECTED_SCRIPTS['linux_si9_root_control.py'], 'census source pin differs')
    return {'pins': pins, 'x86_source': x86['head'], 'ARM_source':
            arm['source_before']['head'], 'current_head': HEAD, 'passed_each': 9,
            'phase_accepted': False}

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
    expect(report.get('source_head') == HEAD and report.get('source_files') == 2409
           and report.get('package_files') == 161 and report.get('payload_files') == 7, 'wrong native source cohort')
    expect(report.get('oracle_assertions') == 18 and report.get('oracle_wait_status') == 0
           and report.get('cleanup') == 'COMPLETE' and report.get('source_before_after_held') is True,
           'native oracle/cleanup evidence failed')
    expect(report.get('runtime_fixture_precreated') is True
           and report.get('product_runtime_creation_accepted') is False
           and report.get('slot_or_initialization_accepted') is False
           and report.get('final_arm_image_accepted') is False, 'component scope widened')
    pack = summary.get('pack', {})
    expect(pack.get('files') == 2409 and pack.get('skipped') == 0
           and pack.get('refused') == {'secret name': 1}, 'execution pack changed')
    return problems


def main():
    require(len(sys.argv) == 1, 'this fixed wrapper accepts no caller args')
    caller_sha = sha(Path(__file__))
    before = source_state()
    artifacts = packet_state()
    ordinary = ordinary_prerequisite()
    census = census_prerequisite()
    command = parser_proof()
    log = HERE / (LABEL + '.log')
    require(not log.exists(), 'never overwrite native evidence')
    require(not (WORK / '.cache/linux-gate' / LABEL).exists(),
            'native label already has evidence; never repeat/adopt it')
    # ONE owned attempt only. This is a local replay fence, not Root authority.
    fd = os.open(HERE / 'ATTEMPT_STARTED.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump({'head': HEAD, 'packet_sha256': PACKET_SHA, 'command': command,
                   'ordinary': ordinary, 'scope': 'ONE fixed component attempt; no retry'}, stream, indent=2)
    state = {'state': 'RUNNING', 'source': before, 'packet': artifacts, 'ordinary': ordinary,
             'command': command, 'census': census, 'phase_accepted': False, 'image_accepted': False}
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
        summaries = sorted((WORK / '.cache/linux-gate' / LABEL).glob('run-*/summary.json'))
        if len(summaries) == 1:
            summary = json.loads(summaries[0].read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        errors.append('summary capture: ' + type(error).__name__)
    findings = result_findings(summary) if summary else ['missing/ambiguous official own summary']
    try:
        caller_after = sha(Path(__file__))
    except OSError as error:
        caller_after = None
        errors.append('caller postguard: ' + type(error).__name__)
    if caller_after != caller_sha:
        errors.append('caller source changed')
    findings.extend(errors)
    if before != after or artifacts != packet_after:
        findings.append('caller source/index/archive/packet changed')
    if native_exit != 0:
        findings.append('official native command returned nonzero or was not started')
    outcome = {'state': 'QUALIFIED_INSTALLED_ARM_COMPONENT_ONLY' if not findings else 'RED_OR_HELD',
               'caller_sha256_before': caller_sha, 'caller_sha256_after': caller_after,
               'exit': native_exit, 'findings': findings, 'source_before': before, 'source_after': after,
               'packet_before': artifacts, 'packet_after': packet_after, 'ordinary': ordinary, 'census': census,
               'summary': summary, 'summary_path': str(summaries[0]) if len(summaries) == 1 else None,
               'log_sha256': sha(log), 'phase_accepted': False, 'image_accepted': False,
               'init_or_slot_accepted': False}
    (HERE / 'RESULT.json').write_text(json.dumps(outcome, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: outcome[k] for k in ('state', 'exit', 'findings', 'log_sha256')}), flush=True)
    return 0 if not findings else 1


if __name__ == '__main__':
    raise SystemExit(main())
