"""One fixed official installed-metadata invocation. No args, retry or cleanup API.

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
CONTEXT = CANONICAL / '.claude/worktrees/p6-installed-registry-control'
WORK = CONTEXT
Q = CANONICAL / '.cache/p6-full-closure/native-installed-metadata-20261107'
FROZEN = Q / 'frozen-current-9c901'
ORDINARY_FROZEN = Q / 'frozen-a1a57'
ORDINARY_HEAD = 'a1a57aac8b35b8f7680c125bb738eadd0d527d5c'
PACKET = BASE / 'packet-arm-metadata-current-v1'
HEAD = '9c90171328a650b17488e5e059b8c5ab129c4d57'
ZIP_SHA = 'f2d624c7373c3d3ed2f3807223e64e4d7da5aef80e8789ad73d5b542f73433ab'
PACKET_SHA = 'dbd14580dfef3dfd382bb5c105b7e89efa906b0f6d9e0203644b0431d2e6d691'
LABEL = 'P6-INSTALLED-METADATA-9C901-ARM'
ORDINARY = 'P6-INSTALLED-METADATA-ORDINARY20-A1A57-X86'
CONTROL = 'sbox-installed-metadata'
PROJECTED_SOURCE_SHA256 = 'a46e58e9401338c9259d2f020d89f5f460f7731bb18569786a5671498bd4885d'
EXPECTED_ORDINARY_SELECTORS = ['tests/unit/scaffold/test_linux_gate_router.py::test_installed_role_public_parser_does_not_offer_root_commands_or_paths', 'tests/unit/scaffold/test_linux_gate_router.py::test_installed_role_judge_refuses_missing_step_and_changed_source', 'tests/unit/scaffold/test_linux_gate_router.py::test_current_courier_provenance_separates_retained_dependencies_from_current_source', 'tests/unit/scaffold/test_linux_gate_router.py::test_metadata_actual_original_builder_closure_preserves_complete_rows_and_false', 'tests/unit/scaffold/test_linux_gate_router.py::test_metadata_captured_builder_refuses_unclaimed_imports', 'tests/unit/scaffold/test_linux_gate_router.py::test_metadata_router_job_has_only_closed_distinct_purpose_without_arguments', 'tests/unit/scaffold/test_linux_gate_router.py::test_metadata_report_does_not_relabel_maintenance_or_accept_approval', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_role_payload_codec_is_canonical_data_without_approval', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_role_payload_does_not_accept_missing_required_source_or_extra_artifact', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_metadata_payload_requires_its_distinct_closed_format_and_eighth_artifact', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_metadata_payload_rejects_noncanonical_eighth_artifact', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_metadata_cleanup_does_not_adopt_an_unknown_lock_or_foreign_sibling', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_metadata_oracle_pin_covers_actual_complete_source_and_old_oracle_stays_distinct']
MANIFEST_SHA = 'ed511be5d58daf9720086eb84d7ef01e0878b1ef88c8bfa82e1ccf00411a0c83'
ORDINARY_GUARD_SHA = '9eb4f159077b5fce675bfe89b448f402df39a5f9ac0f3511b441fe89cb0818d5'
PACKET_PREFLIGHT_SHA = '773cf3480e0fdfb5107b1aea51b704bff03540e3a23e3b577d6fc305e6fd3d8f'
EXPECTED_SCRIPTS = {
    'linux_gate.py': '6a8e5ebf91596afba39f3583c6146999fc59460393a32f83f216466d1d6c5f99',
    'linux_si9_root_control.py': 'd086af8a1e05ce2acb790dd6f37b2d2dbb451d5b29ab623a8e66ad22d97537b6',
}


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def sha(path):
    native = path.lstat()
    require(stat.S_ISREG(native.st_mode) and native.st_nlink == 1 and not path.is_symlink(), 'linked or redirected evidence input')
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
            'branch refs/heads/codex/p6-installed-registry-control' in block,
            'not the claimed genuine source worktree')
    require(sha(FROZEN / 'manifest.json') == MANIFEST_SHA, 'manifest changed before parse')
    manifest = json.loads((FROZEN / 'manifest.json').read_text(encoding='utf-8'))
    require(manifest['head'] == HEAD and manifest['file_count'] == 2412
            and manifest['all_git_blobs_match'] is True, 'wrong full Git basis')
    require(sha(FROZEN / 'frozen.zip') == ZIP_SHA == manifest['archive_sha256'], 'ZIP changed')
    require(sha(FROZEN / 'manifest.json') == MANIFEST_SHA, 'manifest changed')
    require(subprocess.check_output(['git','archive','--format=zip',HEAD], cwd=CONTEXT) == (FROZEN / 'frozen.zip').read_bytes(), 'actual Git archive changed')
    expected = manifest['files']
    projected = {n:d for n,d in expected.items() if n != 'deploy/router/bootstrap.toml'}
    require(hashlib.sha256(json.dumps(projected,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest() == PROJECTED_SOURCE_SHA256, 'projected source constant changed')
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
    require(len(record['inputs']) == 168 and len(record['files']) == 8,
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
    receipt = ORDINARY_FROZEN / (ORDINARY + '-result.json')
    require(sha(receipt) == '7e932f4b0097515da5b757d6433d0996d43e52ca6bbbaff349d0e01c7ac6f573', 'ordinary20 receipt changed')
    result = json.loads(receipt.read_text(encoding='utf-8'))
    require(result['head'] == ORDINARY_HEAD and result['exit'] == 0 and result['qualified'] is True and result['after'] == [], 'ordinary20 source/strict judgement failed')
    require(result['selectors'] == EXPECTED_ORDINARY_SELECTORS, 'ordinary20 selection changed')
    require(sha(ORDINARY_FROZEN / (ORDINARY + '.log')) == 'd756c37115070f5f7f42c43aaf83eccd68e2938e295ecfc4f2b6e1fd7ba3b859', 'ordinary20 raw changed')
    summary = result['summary']
    require(summary['machine'] == 'x86_64' and summary['python'] == '3.14.8' and summary['verdict'] == 'GREEN', 'ordinary20 platform differs')
    report = summary['steps']['pytest-A']['report']
    require(report['outcomes'] == {'passed':20} and report['deselected'] == 0 and report['failures'] == [] and report['skips'] == {}, 'ordinary20 not exact strict scope')
    guards = Q / 'ordinary20-a1a57-v1/GUARDS.json'
    require(sha(guards) == ORDINARY_GUARD_SHA, 'ordinary20 afterguards changed')
    own = json.loads(guards.read_text(encoding='utf-8'))
    require(own['state'] == 'QUALIFIED_ORDINARY20_ONLY' and own['afterguard_errors'] == [], 'ordinary20 guards not closed')
    require(git('diff','--name-only',ORDINARY_HEAD,HEAD).decode().splitlines() == ['docs/HANDOFF.md'], 'new source inputs beyond reviewed coordination')
    return {'head':ORDINARY_HEAD,'passed':20,'raw_inner_head':summary.get('head'), 'receipt_sha256':sha(receipt),'guards_sha256':sha(guards),'scope':'ordinary DATA and default compatibility only; no native Root approval'}








def source_review_prerequisite():
    review = Q / 'ROOT_INTEGRATED_FOUR_FILE_SOURCE_REVIEW.json'
    require(sha(review) == '1aee4c2e51b9bfa81b712338dd446261e66728429717a30c7286fee4a72fd93b', 'integrated Root source review changed')
    packet = Q / 'CURRENT_PACKET_PREFLIGHT_9C901.json'
    require(sha(packet) == PACKET_PREFLIGHT_SHA, 'current source-bound packet qualification changed')
    proof = json.loads(packet.read_text(encoding='utf-8'))
    require(proof['head'] == HEAD and proof['packet_sha256'] == PACKET_SHA and proof['archive_sha256'] == ZIP_SHA and proof['full_files'] == 2412 and proof['projected_files'] == 2411 and proof['input_files'] == 168, 'current packet relation differs')
    return {'source_review_sha256':sha(review),'current_packet_preflight_sha256':sha(packet),'coordination_only':True,'prior_maintenance_or_native35_not_relabelled':True,'phase_accepted':False}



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
    require(ast.literal_eval(choices) == ('si9-fd3', 'sbox-installed-role', CONTROL), 'closed parser grammar changed')
    return [sys.executable, '-I', str(CONTEXT / 'scripts/linux_gate.py'),
            'router-pytest', '--leg', 'A', '--label', LABEL, '--root-control', CONTROL]


def result_findings(summary):
    problems = []
    if type(summary) is not dict:
        return ['official summary is not an object']
    def expect(value, message):
        if not value:
            problems.append(message)
    expect(summary.get('verdict') == 'GREEN' and summary.get('findings') == [], 'official judge not GREEN')
    expect(summary.get('qualification') == 'INSTALLED_ARM_METADATA_COMPONENT_ONLY', 'wrong component qualification')
    expect(summary.get('namespace_removed') is True and summary.get('complete') is True, 'native retirement incomplete')
    expect(summary.get('pytest_leg_accepted') is False and summary.get('phase_accepted') is False, 'false phase/leg claim')
    expect(summary.get('root_control_source') == EXPECTED_SCRIPTS, 'native source pins changed')
    steps = summary.get('steps', {})
    if type(steps) is not dict:
        problems.append('native steps are not an object')
        steps = {}
    expect(set(steps) == {'snapshot','root-control','snapshot-after'}, 'own report steps differ')
    expect(all(type(v) is dict and type(v.get('exit')) is int and v['exit'] == 0 for v in steps.values()), 'native source/control step failed')
    report = summary.get('root_control', {})
    if type(report) is not dict:
        problems.append('native report is not an object')
        report = {}
    pid = report.get('root_pid')
    expect(type(pid) is int and pid > 0, 'native Root pid absent')
    source_sha = PROJECTED_SOURCE_SHA256
    expected = {'format':'linux-gate.root-control.sbox-installed-metadata.v1','case':CONTROL,'root_uid':[0,0,0],'root_gid':[0,0,0],'root_pid':pid,'machine':'aarch64','python_version':'3.14.8','source_head':HEAD,'source_sha256':source_sha,'source_files':2411,'package_files':161,'payload_files':8,'oracle_ast_sha256':'c85cfddc36f2186cb0f9efe60008c1cbf85cc9c6ed5a179d2ab13b8000d0e538','oracle_assertions':15,'oracle_wait_status':0,'source_before_after_held':True,'cleanup':'COMPLETE','removed_prefixes':['/run/trader-sbox-channel','/run/trader-image-control','/run/sbox-local','/opt/sbox-bootstrap','/opt/bootstrap','/opt/wheels','/usr/local/lib/trader-vps'],'runtime_fixture_precreated':True,'product_runtime_creation_accepted':False,'slot_or_initialization_accepted':False,'final_arm_image_accepted':False}
    expect(json.dumps(report,sort_keys=True) == json.dumps(expected,sort_keys=True), 'closed native metadata evidence differs')
    pack = summary.get('pack',{})
    if type(pack) is not dict:
        problems.append('native pack is not an object')
        pack = {}
    expect(pack.get('files') == 2411 and pack.get('skipped') == 0 and pack.get('refused') == {'secret name':1}, 'original declared source projection differs')
    return problems




def guarded_result_findings(summary):
    if not summary:
        return ['missing/ambiguous official own summary']
    try:
        return result_findings(summary)
    except Exception as error:
        return ['official result qualification: ' + type(error).__name__]


def main():
    require(len(sys.argv) == 1, 'this fixed wrapper accepts no caller args')
    caller_sha = sha(Path(__file__))
    require(sha(FROZEN / 'manifest.json') == MANIFEST_SHA, 'fixed manifest changed')
    before = source_state()
    artifacts = packet_state()
    ordinary = ordinary_prerequisite()
    review = source_review_prerequisite()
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
             'command': command, 'source_review': review, 'phase_accepted': False, 'image_accepted': False}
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
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        errors.append('source postguard: ' + type(error).__name__)
    try:
        packet_after = packet_state()
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        errors.append('packet postguard: ' + type(error).__name__)
    try:
        summaries = sorted((CANONICAL / '.cache/linux-gate' / LABEL).glob('run-*/summary.json'))
        if len(summaries) == 1:
            summary = json.loads(summaries[0].read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError, KeyError) as error:
        errors.append('summary capture: ' + type(error).__name__)
    findings = guarded_result_findings(summary)
    try:
        caller_after = sha(Path(__file__))
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        caller_after = None
        errors.append('caller postguard: ' + type(error).__name__)
    if caller_after != caller_sha:
        errors.append('caller source changed')
    try:
        log_sha = sha(log) if log.is_file() else None
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        log_sha = None
        errors.append('log postguard: ' + type(error).__name__)
    findings.extend(errors)
    if before != after or artifacts != packet_after:
        findings.append('caller source/index/archive/packet changed')
    if native_exit != 0:
        findings.append('official native command returned nonzero or was not started')
    outcome = {'state': 'QUALIFIED_INSTALLED_ARM_COMPONENT_ONLY' if not findings else 'RED_OR_HELD',
               'caller_sha256_before': caller_sha, 'caller_sha256_after': caller_after,
               'exit': native_exit, 'findings': findings, 'source_before': before, 'source_after': after,
               'packet_before': artifacts, 'packet_after': packet_after, 'ordinary': ordinary, 'source_review': review,
               'summary': summary, 'summary_path': str(summaries[0]) if len(summaries) == 1 else None,
               'log_sha256': log_sha, 'phase_accepted': False, 'image_accepted': False,
               'init_or_slot_accepted': False}
    (HERE / 'RESULT.json').write_text(json.dumps(outcome, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: outcome[k] for k in ('state', 'exit', 'findings', 'log_sha256')}), flush=True)
    return 0 if not findings else 1


if __name__ == '__main__':
    raise SystemExit(main())
