"""One separately released current-state observation; never replay C186 deployment."""
from pathlib import Path
from types import ModuleType
import base64
import hashlib
import json
import os
import re
import stat
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
E = B / 'reconcile-c186-current-v1'
SCRIPT = R / '_wf/codex-01a187fc/observe_anyio_c186_current_empty_once_20261113.py'
HEAD = '6c8fe9bc8b31f61f87768e94b0069b0bd38a5519'
HOST_SHA = '46b4c5d4c5829b26dda19d8b02f92f875624a378c5bfdbac14ecebaf9c653f63'
BINDING_SHA = 'eba7e5f18df358b07cd6413f15c1dd5cd8aed9975a6d94c38a5a4a5bbcd2beee'
NATIVE_SHA = 'c0e49f4afe71c9fd934b94be3419581da9a35eaf38dec7ff767d7e6ea1909084'
ENVELOPE_SHA = '419d6e5266dd4eb152957acc3308e2f4a9e6fb7ad4849cff1968b61b95e0615a'
CLI_SHA = 'ba251eee7f9d262899cdca42d5a8af49b377c2df12087f7989f9b1c5a957a6d9'
ORIGINAL_RELEASE_SHA = 'f0afc27791104d57239dc226f0f0b310d8cfe4a4eab5e3d8168ced4f4c5f5f44'
ORIGINAL_INTENT_SHA = 'a2f7901082071c0a3ca84967c27255fd7e42558bfaf9d8bf2d5c38b461a57524'
MAX_RAW = 32768
OBSERVATION_FILES = ('OBSERVATION_INTENT.json', 'SOURCE_BEFORE.json', 'PROCESS_BEFORE.json', 'PROCESS_DISPATCH.json',
                     'NATIVE.stdout.bin', 'NATIVE.stderr.bin', 'SOURCE_AFTER.json', 'RESULT.json')
ORIGINAL_TERMINALS = ('ACTUAL_DEPLOY_RESULT_C186.json', 'ACTUAL_DEPLOY_AFTER_C186.json',
                      'ACTUAL_DEPLOY_PREFLIGHT_C186.stdout.bin',
                      'ACTUAL_DEPLOY_PREFLIGHT_C186.stderr.bin', 'JOINED_ENVELOPE_C186.json')


def require(ok, word):
    if not ok:
        raise ValueError(word)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def io(path):
    require(sys.platform == 'win32' and path.is_absolute() and path.is_relative_to(R)
            and '..' not in path.parts, 'CANONICAL_CONTAINED_WINDOWS_PATH_REQUIRED')
    for candidate in (R, *[R.joinpath(*path.relative_to(R).parts[:i])
                            for i in range(1, len(path.relative_to(R).parts) + 1)]):
        extended = Path('\\\\?\\' + str(candidate))
        try:
            info = extended.lstat()
        except FileNotFoundError:
            require(candidate == path, 'EXISTING_PARENT_REQUIRED')
            break
        require(not stat.S_ISLNK(info.st_mode)
                and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                'REPARSE_POINT_REFUSED')
    return Path('\\\\?\\' + str(path))


def read(path, limit=3 * 1048576):
    target = io(path)
    before = target.stat()
    require(stat.S_ISREG(before.st_mode) and before.st_size <= limit, 'BOUNDED_REGULAR_FILE_REQUIRED')
    raw = target.read_bytes()
    after = target.stat()
    require(before == after and len(raw) == before.st_size, 'PUBLIC_INPUT_CHANGED_DURING_READ')
    return raw


def pinned(path, expected):
    raw = read(path)
    require(digest(raw) == expected, 'PINNED_PUBLIC_INPUT_CHANGED')
    return raw


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8')


def put(name, raw):
    require(name in OBSERVATION_FILES and type(raw) is bytes and len(raw) <= MAX_RAW,
            'FINITE_BOUNDED_OBSERVATION_OUTPUT_REQUIRED')
    target = io(E / name)
    with target.open('xb') as stream:
        stream.write(raw)
    require(read(E / name, MAX_RAW) == raw, 'PERSISTED_OBSERVATION_BYTES_CHANGED')
    return digest(raw)


def original_state():
    require(all(not io(B / name).exists() for name in ORIGINAL_TERMINALS),
            'ORIGINAL_TERMINAL_OR_CAPTURE_APPEARED')
    pinned(B / 'ACTUAL_DEPLOY_INTENT_C186.json', ORIGINAL_INTENT_SHA)
    pinned(B / 'ROOT_DEPLOY_RELEASE_C186.json', ORIGINAL_RELEASE_SHA)


def source_probe(driver_sha, release_sha, prepared_sha):
    paths = {'driver': (SCRIPT, driver_sha), 'host': (B / 'transport_host_c186.py', HOST_SHA),
             'cli': (R / '.claude/worktrees/run-p6-longpath-c186-pg/scripts/sync_state.py', CLI_SHA),
             'native': (B / 'native_maintenance_DRAFT.py', NATIVE_SHA),
             'envelope': (B / 'BOUND_ENVELOPE.json', ENVELOPE_SHA),
             'binding': (B / 'BOUND_TRANSPORT_C186.json', BINDING_SHA),
             'original_release': (B / 'ROOT_DEPLOY_RELEASE_C186.json', ORIGINAL_RELEASE_SHA),
             'original_intent': (B / 'ACTUAL_DEPLOY_INTENT_C186.json', ORIGINAL_INTENT_SHA),
             'observation_release': (E / 'ROOT_RELEASE.json', release_sha),
             'preparation': (E / 'PREPARED_V2.json', prepared_sha)}
    report = {}
    for name, (path, expected) in paths.items():
        row = {'expected_sha256': expected}
        try:
            row['actual_sha256'] = digest(read(path))
            row['exact'] = row['actual_sha256'] == expected
        except BaseException as exc:
            row['failure_type'] = type(exc).__name__
            row['exact'] = False
        report[name] = row
    return report


def process_observation(ctx, output_name):
    # Only booleans/PIDs leave this local census; unrelated command lines stay unreported.
    command = (
        "$ErrorActionPreference='Stop'; $taskRows=@(Get-CimInstance Win32_Process "
        "-Filter \"Name='python.exe' OR Name='pythonw.exe' OR Name='python3.exe'\" "
        "| Where-Object {$_.ProcessId -ne " + str(os.getpid()) + "} | ForEach-Object {"
        "$taskCmd=[string]$_.CommandLine; [pscustomobject]@{pid=[int]$_.ProcessId;"
        "parent=[int]$_.ParentProcessId; original=($taskCmd -like "
        "'*run_anyio_original_deploy_c186_once_20261113.py*' -or "
        "$taskCmd -like '*transport_host_c186.py*'); opaque=($taskCmd -match ' -I -$' "
        "-or $taskCmd -match ' -I -c ' -or [string]::IsNullOrWhiteSpace($taskCmd))}}); "
        "[pscustomobject]@{format='root.c186-process-observation.v1';rows=$taskRows} "
        '| ConvertTo-Json -Compress -Depth 3'
    )
    result = ctx.runner(['C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe',
                         '-NoProfile', '-NonInteractive', '-Command', command],
                        env=ctx.env, timeout=30.0)
    require(type(result.code) is int and type(result.out) is bytes and type(result.err) is bytes,
            'ORIGINAL_LOCAL_RUNNER_DONE_REQUIRED')
    put(output_name, encoded({'exit': result.code, 'stdout_bytes': len(result.out),
        'stderr_bytes': len(result.err), 'stdout_full_sha256': digest(result.out),
        'stderr_full_sha256': digest(result.err),
        'stdout_capture_base64': base64.b64encode(result.out[:8192]).decode('ascii'),
        'stderr_capture_base64': base64.b64encode(result.err[:8192]).decode('ascii'),
        'captured_complete': len(result.out) <= 8192 and len(result.err) <= 8192}))
    require(result.code == 0 and result.err == b'' and len(result.out) <= 8192,
            'BOUNDED_LOCAL_PROCESS_CENSUS_REQUIRED')
    report = json.loads(result.out.decode('utf-8-sig'))
    require(type(report) is dict and set(report) == {'format', 'rows'}
            and report['format'] == 'root.c186-process-observation.v1'
            and type(report['rows']) is list and len(report['rows']) <= 256,
            'EXACT_LOCAL_PROCESS_CENSUS_REQUIRED')
    for row in report['rows']:
        require(type(row) is dict and set(row) == {'pid', 'parent', 'original', 'opaque'}
                and type(row['pid']) is int and row['pid'] > 0 and type(row['parent']) is int
                and type(row['original']) is bool and type(row['opaque']) is bool,
                'EXACT_LOCAL_PROCESS_ROW_REQUIRED')
    require(not any(row['original'] or row['opaque'] for row in report['rows']),
            'MATCHING_OR_OPAQUE_ORIGINAL_RUN_HOLD')


def main():
    state = {'format': 'root.anyio-c186-current-observation.v1', 'status': 'HOLD',
             'scope': 'CURRENT_STATE_ONLY_NOT_ORIGINAL_ATTEMPT_RESULT_OR_PHASE_ACCEPTANCE',
             'native_requests': 0, 'source_head': HEAD, 'runner_lock_observed': False,
             'original_attempt_outcome': 'UNKNOWN', 'operation_failure_type': None,
             'capture_failure_type': None, 'source_pin_failure_type': None}
    failure = None
    host = None
    before = None
    done = None
    prepared = None
    released = None
    result_hash = None
    try:
        require(len(sys.argv) == 2 and re.fullmatch('[0-9a-f]{64}', sys.argv[1]) is not None,
                'EXACT_ROOT_RELEASE_SHA_REQUIRED')
        require(Path(__file__) == SCRIPT, 'EXACT_ORCHESTRATOR_PATH_REQUIRED')
        require(all(not io(E / name).exists() for name in OBSERVATION_FILES),
                'ONE_CURRENT_OBSERVATION_ONLY')
        released = json.loads(pinned(E / 'ROOT_RELEASE.json', sys.argv[1]))
        required_release = {'format', 'action', 'status', 'one_attempt', 'prepared_sha256',
                            'driver_sha256', 'original_release_sha256', 'binding_sha256',
                            'native_window', 'host'}
        require(type(released) is dict and set(released) == required_release
                and released['format'] == 'root.anyio-c186-reconciliation-release.v1'
                and released['action'] == 'OBSERVE_CURRENT_EMPTY_ONLY'
                and released['status'] == 'RELEASED_ONE_READ_ONLY_OBSERVATION'
                and released['one_attempt'] is True and released['host'] == 'trader@172.31.0.3:22'
                and released['original_release_sha256'] == ORIGINAL_RELEASE_SHA
                and released['binding_sha256'] == BINDING_SHA
                and released['native_window'] == 'ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP',
                'EXACT_SEPARATE_ROOT_READ_ONLY_RELEASE_REQUIRED')
        prepared = json.loads(pinned(E / 'PREPARED_V2.json', released['prepared_sha256']))
        require(prepared['driver_sha256'] == released['driver_sha256']
                and prepared['status'] == 'PREPARED_NOT_EXECUTED_NO_RELEASE',
                'REVIEWED_PREPARATION_REQUIRED')
        pinned(SCRIPT, released['driver_sha256'])
        original_state()
        raw_host = pinned(B / 'transport_host_c186.py', HOST_SHA)
        host = ModuleType('_root_c186_read_only_reconcile'); host.__file__ = str(B / 'transport_host_c186.py')
        exec(compile(raw_host, host.__file__, 'exec'), host.__dict__)
        before = host.bound_inputs(B / 'BOUND_TRANSPORT_C186.json', BINDING_SHA)
        require(digest(before[1]) == NATIVE_SHA and digest(before[3]) == ENVELOPE_SHA,
                'ORIGINAL_NATIVE_HELPER_AND_ENVELOPE_REQUIRED')
        native_cli = pinned(host.CLI, CLI_SHA)
        state['release_sha256'] = sys.argv[1]
        state['driver_sha256'] = released['driver_sha256']
        state['binding_sha256'] = BINDING_SHA
        state['intent_sha256'] = put('OBSERVATION_INTENT.json', encoded({
            'action': 'ONE_READ_ONLY_NATIVE_PREFLIGHT', 'root_release_sha256': sys.argv[1],
            'original_intent_sha256': ORIGINAL_INTENT_SHA, 'original_attempt_outcome': 'UNKNOWN'}))
        source_before = source_probe(released['driver_sha256'], sys.argv[1], released['prepared_sha256'])
        put('SOURCE_BEFORE.json', encoded(source_before))
        require(all(row['exact'] for row in source_before.values()), 'INITIAL_SOURCE_PINS_NOT_EXACT')
        state['source_pins_before_exact'] = True
        with host.original_cli(native_cli) as cli:
            platform_host = cli.Host()
            ctx = cli.make_context(R, runner=platform_host.runner, environ=platform_host.environ,
                                   home=platform_host.home, system=platform_host.system,
                                   create=False, allow_deletions=False)
            require(ctx.repo == R and ctx.common == R / '.git' and ctx.git_dir == R / '.git'
                    and ctx.machine == 'win-naji', 'ORIGINAL_ENROLLED_CANONICAL_CONTEXT_REQUIRED')
            process_observation(ctx, 'PROCESS_BEFORE.json')
            with cli.held_lock(ctx, 3600.0, break_lock=False):
                original_state()
                require(host.bound_inputs(B / 'BOUND_TRANSPORT_C186.json', BINDING_SHA) == before,
                        'ORIGINAL_BOUND_INPUTS_CHANGED')
                manifest = cli.load_manifest(ctx, host.SELECTED)
                require(manifest.host == 'trader@172.31.0.3' and manifest.port == 22
                        and not manifest.auto_deploy and not manifest.refused
                        and len(manifest.entries) == 10, 'EXACT_SELECTED_MANIFEST_REQUIRED')
                command = cli.quote_argv(['python3', '-I', '-B', '-', 'preflight', before[3].decode('utf-8')])
                argv = cli.ssh_argv(manifest, ctx.home, command, cli.openssh_tool(ctx, 'ssh'))
                process_observation(ctx, 'PROCESS_DISPATCH.json')
                original_state()
                pinned(SCRIPT, released['driver_sha256'])
                state['native_requests'] = 1
                done = ctx.runner(argv, env=ctx.env, stdin=before[1], timeout=120.0)
                require(type(done.code) is int and type(done.out) is bytes and type(done.err) is bytes,
                        'ORIGINAL_RUNNER_DONE_REQUIRED')
                state['native_exit'] = done.code
                require(done.code == 0 and done.err == b'' and len(done.out) <= 8192,
                        'STRICT_BOUNDED_NATIVE_PREFLIGHT_REQUIRED')
                report = json.loads(done.out.decode('utf-8'))
                expected_runtime = {'system': 'linux', 'machine': 'aarch64', 'python': '3.14.8',
                                    'hostname': 'trader-test', 'uid': [1000, 1000, 1000],
                                    'gid': [1000, 1000, 1000], 'glibc': ['glibc', '2.41'],
                                    'python_executable': '/usr/local/bin/python3'}
                require(type(report) is dict and set(report) == {'format', 'mode', 'source_head',
                        'status', 'created', 'removed_files', 'removed_directories', 'runtime', 'data_after'}
                        and report['format'] == 'anyio.native-observation.v1'
                        and report['mode'] == 'preflight' and report['source_head'] == HEAD
                        and report['status'] == 'FRESH_EMPTY_TASK_OBSERVED'
                        and report['runtime'] == expected_runtime
                        and report['data_after'] == [66304, 22549396, 1000, 1000, 488]
                        and report['created'] == [] and report['removed_files'] == []
                        and report['removed_directories'] == [], 'EXACT_EMPTY_CURRENT_STATE_REQUIRED')
                original_state()
                require(host.bound_inputs(B / 'BOUND_TRANSPORT_C186.json', BINDING_SHA) == before,
                        'ORIGINAL_BOUND_INPUTS_CHANGED')
                state['status'] = 'CURRENT_ORIGINAL_TASK_EMPTY_OBSERVED'
                state['original_directories_validated_by_pinned_helper'] = True
    except BaseException as exc:
        failure = exc
        state['operation_failure_type'] = type(exc).__name__
        if type(exc) is ValueError:
            state['operation_failure_word'] = str(exc)
        state['status'] = 'HOLD'
    finally:
        try:
            if done is not None:
                require(type(done.code) is int and type(done.out) is bytes and type(done.err) is bytes,
                        'ORIGINAL_RUNNER_DONE_REQUIRED')
                state['native_exit'] = done.code
                for key, raw in [('stdout', done.out), ('stderr', done.err)]:
                    state[key + '_bytes'] = len(raw)
                    state[key + '_full_sha256'] = digest(raw)
                    state[key + '_captured_complete'] = len(raw) <= MAX_RAW
                    state[key + '_capture_sha256'] = put('NATIVE.' + key + '.bin', raw[:MAX_RAW])
                require(len(done.out) <= MAX_RAW and len(done.err) <= MAX_RAW,
                        'NATIVE_OUTPUT_EXCEEDS_ARCHIVE_BOUND')
        except BaseException as exc:
            state['capture_failure_type'] = type(exc).__name__
            state['status'] = 'HOLD'
            if failure is None:
                failure = exc
        try:
            require(released is not None and host is not None and before is not None,
                    'INITIAL_SOURCE_PINS_NOT_ESTABLISHED')
            source_after = source_probe(released['driver_sha256'], sys.argv[1], released['prepared_sha256'])
            try:
                source_after['bound_inputs'] = {'exact': host.bound_inputs(
                    B / 'BOUND_TRANSPORT_C186.json', BINDING_SHA) == before}
            except BaseException as exc:
                source_after['bound_inputs'] = {'exact': False, 'failure_type': type(exc).__name__}
            put('SOURCE_AFTER.json', encoded(source_after))
            require(all(row['exact'] for row in source_after.values()), 'FINAL_SOURCE_PINS_NOT_EXACT')
            original_state()
            state['source_pins_before_after_exact'] = True
        except BaseException as exc:
            state['source_pin_failure_type'] = type(exc).__name__
            state['source_pins_before_after_exact'] = False
            state['status'] = 'HOLD'
            if failure is None:
                failure = exc
        try:
            result_hash = put('RESULT.json', encoded(state))
        except BaseException as exc:
            state['terminal_capture_failure_type'] = type(exc).__name__
            state['status'] = 'HOLD'
            if failure is None:
                failure = exc
    print(json.dumps({'result_sha256': result_hash, **state}, sort_keys=True), flush=True)
    return 1 if failure is not None or state['status'] != 'CURRENT_ORIGINAL_TASK_EMPTY_OBSERVED' else 0


if __name__ == '__main__':
    raise SystemExit(main())
