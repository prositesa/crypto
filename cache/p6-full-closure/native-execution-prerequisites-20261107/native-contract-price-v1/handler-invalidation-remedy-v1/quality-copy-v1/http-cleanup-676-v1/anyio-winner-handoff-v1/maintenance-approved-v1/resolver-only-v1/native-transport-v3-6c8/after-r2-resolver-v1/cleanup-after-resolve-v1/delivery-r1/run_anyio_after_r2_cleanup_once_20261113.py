"""Root-only original owned cleanup after archived R2 resolution; import performs no IO."""
from pathlib import Path
from types import ModuleType
import hashlib
import json
import re
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
D = B / 'original-deploy-r2-v1'
RE = B / 'after-r2-resolver-v1'
E = RE / 'cleanup-after-resolve-v1'
CALLER = R / '_wf/codex-01a187fc/run_anyio_after_r2_cleanup_once_20261113.py'
LIBRARY = R / '_wf/codex-01a187fc/run_anyio_after_r2_resolve_once_20261113.py'
LIBRARY_SHA = 'f3a0f927e90d1f99096f6cd66a46ef3762cfa02d0c289a194b1bcad88f22cf49'
HEAD = '6c8fe9bc8b31f61f87768e94b0069b0bd38a5519'
HOST_SHA = '9283139c561a0264aaab680cdc1059e8161945799d25e1a6cdf4c346f64fc0fd'
DEPENDENCY_FREEZE_SHA = '32a077e55480eb4696c55fdc80d48dce44f0e37a03764ec8cdf70605f02cf92e'
CLAIM_SHA = '57ba1269fe3c9ead09ebb67330e1e4424c6d4fdba3fb8eabf9e18c63e2a1aa7c'
ACTION = 'CLEANUP_EXACT_OWN_NAMESPACE'
SCOPE = 'ONE_ORIGINAL_CLEANUP_AFTER_ARCHIVED_RESOLVE_NO_RESOLVE_INSTALL_ADOPTION_OR_ORDINARY_WINDOW_RELEASE'
FIXED_RECEIPTS = {
    'ACTUAL_RESOLVE.json': '3301b7e799df15943ce33490be5e3833cfbd54dba931541da669c971a7ee0e78',
    'ACTUAL_RESOLVE.stdout.bin': '3301b7e799df15943ce33490be5e3833cfbd54dba931541da669c971a7ee0e78',
    'ACTUAL_RESOLVE.stderr.bin': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'ACTUAL_RESOLVE_RESULT.json': '223e84a852ebe64bc0104ecafef7c230598d28a4c39fbc91f0d52466151f0e8e',
    'ACTUAL_RESOLVE_INTENT.json': '590acb0cc11e412a8be5d9ea4134c1c93f21a48da9332469f737a427457d5f8a',
    'ROOT_RESOLVE_RELEASE.json': 'd706534051f5a66855f67617bd824df8830bee7ecc7bf51b591d99b3d9f2a56b',
    'ROOT_TERMINAL_VERIFICATION.json': '3f691796f688a043db47f376e443ec7053569e421a1721494ee5c5dbed96335b',
    'NATIVE_CLEANUP_CALLER_CLAIM.json': CLAIM_SHA,
}
OUTPUT_NAMES = (
    'ACTUAL_CLEANUP_INTENT.json', 'ACTUAL_CLEANUP_RESULT.json',
    'ACTUAL_CLEANUP.stdout.bin', 'ACTUAL_CLEANUP.stderr.bin', 'ACTUAL_CLEANUP.json',
)
RELEASE_KEYS = frozenset({
    'format', 'source_head', 'action', 'status', 'scope', 'one_attempt',
    'driver_sha256', 'host_sha256', 'binding_sha256', 'ack_sha256',
    'review_sha256', 'fresh_local_census_sha256',
})


def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def put(name, raw):
    assert type(raw) is bytes and len(raw) <= 3 * 1048576
    with io(E / name).open('xb') as f:
        f.write(raw)
    assert io(E / name).read_bytes() == raw
    return digest(raw)


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8')


def required_binding(driver_sha):
    """Pure metadata only; this DATA creates no ACK, release, intent or execution."""
    assert type(driver_sha) is str and re.fullmatch('[0-9a-f]{64}', driver_sha)
    return {
        'format': 'root.anyio-after-resolve-cleanup-binding.v1',
        'source_head': HEAD, 'action': ACTION, 'scope': SCOPE,
        'driver_sha256': driver_sha, 'host_sha256': HOST_SHA,
        'original_resolver_caller_sha256': LIBRARY_SHA,
        'original47_dependency_freeze_sha256': DEPENDENCY_FREEZE_SHA,
        'fixed_resolver_receipt_sha256': FIXED_RECEIPTS,
    }


def r2_inputs(host):
    """Read-only original f3 custody plus the fixed47 and archived actual resolve receipt."""
    freeze_raw = host.pinned(RE / 'SOURCE_FREEZE.json', DEPENDENCY_FREEZE_SHA)
    dependencies = json.loads(freeze_raw)['current_dependency_files']
    assert type(dependencies) is dict and len(dependencies) == 47
    frozen = {}
    for name, pin in dependencies.items():
        raw = host.pinned(R / name, pin['sha256'])
        assert len(raw) == pin['bytes']
        frozen[name] = raw
    library_raw = host.pinned(LIBRARY, LIBRARY_SHA)
    assert len(library_raw) == 25554
    library = ModuleType('_root_cleanup_readonly_original_f3_inputs')
    library.__file__ = str(LIBRARY)
    exec(compile(library_raw, str(LIBRARY), 'exec'), library.__dict__)
    assert library.R == R and library.B == B and library.D == D and library.E == RE
    assert library.HEAD == HEAD and library.HOST_SHA == HOST_SHA
    bound, joined_raw, fixed = library.r2_inputs(host)
    retained = {name: host.pinned(RE / name, sha) for name, sha in FIXED_RECEIPTS.items()}
    claim = json.loads(retained['NATIVE_CLEANUP_CALLER_CLAIM.json'])
    assert claim['scope'] == 'PREPARE_ONLY_ONE_ORIGINAL_CLEANUP_MODE_CALLER; NO_NATIVE_EXECUTION_RELEASE_ACK_INTENT'
    assert claim['original_f3_resolve_caller_sha256'] == LIBRARY_SHA
    assert claim['original_host_sha256'] == HOST_SHA
    assert claim['original_native_handler_sha256'] == digest(bound[1])
    assert claim['original_joined_sha256'] == digest(joined_raw)
    assert claim['actual_resolve_capture_sha256'] == FIXED_RECEIPTS['ACTUAL_RESOLVE.json']
    assert claim['actual_resolve_result_sha256'] == FIXED_RECEIPTS['ACTUAL_RESOLVE_RESULT.json']
    resolve_release_raw = retained['ROOT_RESOLVE_RELEASE.json']
    resolve_release = json.loads(resolve_release_raw)
    assert resolve_release['driver_sha256'] == LIBRARY_SHA
    prior_release = library.release_inputs(host, resolve_release, resolve_release_raw)
    result = json.loads(retained['ACTUAL_RESOLVE_RESULT.json'])
    assert result['source_head'] == HEAD and result['action'] == 'RESOLVE_PACKAGE_LOCK'
    assert result['one_attempt'] is True and result['remote_requests'] == 1
    assert result['exit'] == result['resolver_exit'] == 0
    assert result['driver_sha256'] == LIBRARY_SHA and result['release_sha256'] == digest(resolve_release_raw)
    assert result['status'] == 'ORIGINAL_NATIVE_RESOLUTION_CAPTURED_NO_INSTALL_OR_CLEANUP'
    assert result['native_status'] == 'GENUINE_NATIVE_RESOLUTION_CAPTURED'
    assert result['source_inputs_still_pinned'] is True
    assert result['prior_c186_outcome'] == 'UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE'
    assert result['cleanup_capture_sha256'] == FIXED_RECEIPTS['ACTUAL_RESOLVE.json']
    assert result['stdout_sha256'] == FIXED_RECEIPTS['ACTUAL_RESOLVE.stdout.bin']
    assert result['stderr_sha256'] == FIXED_RECEIPTS['ACTUAL_RESOLVE.stderr.bin']
    resolve_raw = retained['ACTUAL_RESOLVE.json']
    assert resolve_raw == retained['ACTUAL_RESOLVE.stdout.bin'] and retained['ACTUAL_RESOLVE.stderr.bin'] == b''
    assert len(resolve_raw) == result['stdout_bytes'] == 61314 and result['stderr_bytes'] == 0
    helper = host.load_helper(bound[1])
    joined = json.loads(joined_raw)
    assert host.validate_cleanup_capture(helper, joined, resolve_raw) == FIXED_RECEIPTS['ACTUAL_RESOLVE.json']
    report = json.loads(resolve_raw)
    assert set(report) == {'format', 'mode', 'source_head', 'status', 'created', 'removed_files', 'removed_directories', 'runtime', 'files', 'data_after', 'resolver'}
    assert report['created'] == report['removed_files'] == report['removed_directories'] == []
    assert report['status'] == 'GENUINE_NATIVE_RESOLUTION_CAPTURED' and report['data_after'] == joined['data_id']
    assert report['resolver']['exit'] == 0 and report['resolver']['bounded'] is True
    assert report['resolver']['output_limit_hit'] is False
    intent = json.loads(retained['ACTUAL_RESOLVE_INTENT.json'])
    assert intent['driver_sha256'] == LIBRARY_SHA and intent['release_sha256'] == digest(resolve_release_raw)
    assert intent['one_attempt'] is True and intent['prior_c186_outcome'] == result['prior_c186_outcome']
    verified = json.loads(retained['ROOT_TERMINAL_VERIFICATION.json'])
    assert verified['status'] == 'ROOT_VERIFIED_ORIGINAL_NATIVE_RESOLUTION_ONLY_NO_INSTALL_OR_PHASE_ACCEPTANCE'
    assert verified['report_sha256'] == digest(resolve_raw)
    assert verified['result_sha256'] == FIXED_RECEIPTS['ACTUAL_RESOLVE_RESULT.json']
    assert verified['current47_inputs_exact'] is True and verified['one_original_request'] == 1
    return bound, joined_raw, fixed, frozen, retained, prior_release


def validate_cleanup_report(helper, joined, original_runtime, code, raw, stderr):
    """Parse only original cleanup evidence; never create a native result or delete locally."""
    assert type(code) is int and code == 0 and type(stderr) is bytes and stderr == b''
    assert type(raw) is bytes and len(raw) <= 3 * 1048576
    report = json.loads(raw)
    assert type(report) is dict and set(report) == {
        'format', 'mode', 'source_head', 'status', 'created', 'removed_files',
        'removed_directories', 'runtime', 'files', 'data_after',
    }
    assert report['format'] == 'anyio.native-observation.v1' and report['mode'] == 'cleanup'
    assert report['source_head'] == HEAD and report['status'] == 'EXACT_OWN_NAMESPACE_REMOVED'
    assert report['runtime'] == original_runtime and report['files'] == joined['files']
    assert report['created'] == [] and report['data_after'] == joined['data_id']
    assert report['removed_files'] == list(reversed(tuple(helper.ASSETS)))
    assert report['removed_directories'] == list(reversed(helper.DIRS))
    assert len(report['removed_files']) == 10 and len(report['removed_directories']) == 6
    # Exact C0e sets this status only after data_current + absent(TASK), and any
    # close failure changes it to PARTIAL_HOLD. No separate after-ID claim is minted.
    return report



def release_inputs(host, release, release_raw):
    """Pin Root's later actual review and manual census; no executable PID-absence claim."""
    assert io(E / 'ROOT_CLEANUP_RELEASE.json').read_bytes() == release_raw
    binding_raw = host.pinned(E / 'ROOT_CLEANUP_BINDING.json', release['binding_sha256'])
    assert json.loads(binding_raw) == required_binding(release['driver_sha256'])
    ack_raw = host.pinned(E / 'ROOT_CLEANUP_ACK.json', release['ack_sha256'])
    host.validate_ack(json.loads(ack_raw), release['binding_sha256'], ACTION, release['driver_sha256'])
    review_raw = host.pinned(E / 'ROOT_CLEANUP_CALLER_SOURCE_REVIEW.json', release['review_sha256'])
    review = json.loads(review_raw)
    assert review == {
        'format': 'root.anyio-after-resolve-cleanup-source-review.v1',
        'status': 'CLOSED0_SOURCE_ONLY', 'source_head': HEAD,
        'driver_sha256': release['driver_sha256'], 'host_sha256': HOST_SHA,
        'binding_sha256': release['binding_sha256'],
    }
    census_raw = host.pinned(E / 'ROOT_FRESH_LOCAL_CENSUS.json', release['fresh_local_census_sha256'])
    assert len(census_raw) <= 1048576
    census = json.loads(census_raw)
    assert set(census) == {
        'format', 'status', 'observed_utc', 'source_head', 'driver_sha256',
        'original_c186_intent_sha256', 'r2_intent_sha256', 'resolve_intent_sha256', 'current_native_operation',
        'matching_original_continuations', 'unresolved_opaque_python', 'native_ssh_continuations',
        'raw_observation_sha256',
    }
    assert census['format'] == 'root.anyio-after-resolve-cleanup-local-census.v1'
    assert census['status'] == 'NO_MATCHING_OR_UNRESOLVED_OPAQUE_CONTINUATION_OBSERVED'
    assert type(census['observed_utc']) is str and census['observed_utc']
    assert census['source_head'] == HEAD and census['driver_sha256'] == release['driver_sha256']
    assert census['original_c186_intent_sha256'] == 'a2f7901082071c0a3ca84967c27255fd7e42558bfaf9d8bf2d5c38b461a57524'
    assert census['r2_intent_sha256'] == '1ac55b0fd531f7372adea1aa338b47b49e67edd78a568bf1ca3e1270a95d1e95'
    assert census['resolve_intent_sha256'] == FIXED_RECEIPTS['ACTUAL_RESOLVE_INTENT.json']
    assert census['current_native_operation'] is False
    assert census['matching_original_continuations'] == census['unresolved_opaque_python'] == census['native_ssh_continuations'] == []
    assert type(census['raw_observation_sha256']) is str and re.fullmatch('[0-9a-f]{64}', census['raw_observation_sha256'])
    observation_raw = host.pinned(E / 'ROOT_FRESH_LOCAL_CENSUS_RAW.json', census['raw_observation_sha256'])
    assert len(observation_raw) <= 1048576 and type(json.loads(observation_raw)) is dict
    # Root must obtain this observation immediately before release/dispatch and retain
    # the exclusive maintenance window. No age policy or claimed live watcher is added.
    return binding_raw, ack_raw, review_raw, census_raw, observation_raw


def run(release_sha):
    assert Path(__file__) == CALLER
    release_raw = io(E / 'ROOT_CLEANUP_RELEASE.json').read_bytes()
    assert digest(release_raw) == release_sha
    release = json.loads(release_raw)
    assert type(release) is dict and set(release) == RELEASE_KEYS
    assert release['format'] == 'root.anyio-after-resolve-cleanup-release.v1'
    assert release['source_head'] == HEAD and release['action'] == ACTION
    assert release['status'] == 'RELEASED_UNEXECUTED' and release['scope'] == SCOPE
    assert release['one_attempt'] is True and release['driver_sha256'] == digest(io(CALLER).read_bytes())
    for key in ('driver_sha256', 'host_sha256', 'binding_sha256', 'ack_sha256', 'review_sha256', 'fresh_local_census_sha256'):
        assert type(release[key]) is str and re.fullmatch('[0-9a-f]{64}', release[key])
    host_path = D / 'transport_host_R2_DRAFT.py'
    host_raw = io(host_path).read_bytes()
    assert digest(host_raw) == HOST_SHA == release['host_sha256']
    host = ModuleType('_root_after_r2_original_cleanup')
    host.__file__ = str(host_path)
    exec(compile(host_raw, str(host_path), 'exec'), host.__dict__)
    assert host.HEAD == HEAD
    before = r2_inputs(host)
    before_release = release_inputs(host, release, release_raw)
    assert all(not io(E / name).exists() for name in OUTPUT_NAMES)
    state = {
        'source_head': HEAD, 'action': ACTION, 'one_attempt': True,
        'remote_requests': 0, 'status': 'HOLD', 'release_sha256': release_sha,
        'driver_sha256': release['driver_sha256'],
        'r2_deploy_result_sha256': '628e1138964576a3e260247f738830652fba14561f465df61b9a28e3d9d1242f',
        'prior_c186_outcome': 'UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE',
        'resolver_result_sha256': FIXED_RECEIPTS['ACTUAL_RESOLVE_RESULT.json'],
        'resolver_capture_sha256': FIXED_RECEIPTS['ACTUAL_RESOLVE.json'],
    }
    put(OUTPUT_NAMES[0], json_bytes(state))
    capture = {}
    operation_failure = None
    result_sha = None
    print('ORIGINAL_NATIVE_CLEANUP_WAITING_FOR_ORIGINAL_MUTEX', flush=True)
    try:
        with host.original_cli(host.pinned(host.CLI, host.CLI_SHA)) as cli:
            original = cli.Host()
            ctx = cli.make_context(R, runner=original.runner, environ=original.environ, home=original.home, system=original.system, create=False, allow_deletions=False)
            assert ctx.repo == R and ctx.common == R / '.git' and ctx.git_dir == R / '.git'
            with cli.held_lock(ctx, 3600.0, break_lock=False):
                assert r2_inputs(host) == before
                assert release_inputs(host, release, release_raw) == before_release
                host.pinned(CALLER, release['driver_sha256'])
                manifest = cli.load_manifest(ctx, host.SELECTED)
                assert manifest.host == 'trader@172.31.0.3' and manifest.port == 22 and not manifest.auto_deploy and not manifest.refused
                native = before[0][1]
                joined_raw = before[1]
                command = cli.quote_argv(['python3', '-I', '-B', '-', 'cleanup', joined_raw.decode('utf-8')])
                argv = cli.ssh_argv(manifest, ctx.home, command, cli.openssh_tool(ctx, 'ssh'))
                state['remote_requests'] = 1
                done = ctx.runner(argv, env=ctx.env, stdin=native, timeout=120.0)
                capture['cleanup'] = done
                assert type(done.code) is int and type(done.out) is bytes and type(done.err) is bytes
                state.update(exit=done.code, stdout_bytes=len(done.out), stderr_bytes=len(done.err))
                helper = host.load_helper(native)
                archived = before[4]['ACTUAL_RESOLVE.json']
                state['cleanup_capture_sha256'] = host.validate_cleanup_capture(helper, json.loads(joined_raw), archived)
                report = validate_cleanup_report(helper, json.loads(joined_raw), json.loads(archived)['runtime'], done.code, done.out, done.err)
                state['native_status'] = report['status']
                state['removed_files'] = report['removed_files']
                state['removed_directories'] = report['removed_directories']
                assert r2_inputs(host) == before
                capture['validated_report'] = done.out
                state['status'] = 'ORIGINAL_EXACT_OWN_NAMESPACE_REMOVED_NO_ORDINARY_WINDOW_RELEASE'
    except BaseException as failure:
        operation_failure = failure
        state['failure_type'] = type(failure).__name__
        state['status'] = 'HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
    finally:
        try:
            done = capture.get('cleanup')
            if done is not None:
                assert type(done.code) is int and type(done.out) is bytes and type(done.err) is bytes
                state['stdout_sha256'] = put(OUTPUT_NAMES[2], done.out)
                state['stderr_sha256'] = put(OUTPUT_NAMES[3], done.err)
            if 'validated_report' in capture:
                put(OUTPUT_NAMES[4], capture['validated_report'])
        except BaseException as failure:
            state['capture_failure_type'] = type(failure).__name__
            state['status'] = 'HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
            if operation_failure is None:
                operation_failure = failure
        try:
            state['source_inputs_still_pinned'] = r2_inputs(host) == before
            assert state['source_inputs_still_pinned']
            assert release_inputs(host, release, release_raw) == before_release
            host.pinned(CALLER, release['driver_sha256'])
            host.pinned(host.CLI, host.CLI_SHA)
        except BaseException as failure:
            state['source_pin_failure_type'] = type(failure).__name__
            state['status'] = 'HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
            if operation_failure is None:
                operation_failure = failure
        try:
            result_sha = put(OUTPUT_NAMES[1], json_bytes(state))
        except BaseException as failure:
            state['terminal_capture_failure_type'] = type(failure).__name__
            state['status'] = 'HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
            if operation_failure is None:
                operation_failure = failure
        print('ACTUAL_CLEANUP_RESULT_SHA256', result_sha, flush=True)
        print(json.dumps(state), flush=True)
    if operation_failure is not None:
        raise operation_failure


if __name__ == '__main__':
    assert len(sys.argv) == 2 and re.fullmatch('[0-9a-f]{64}', sys.argv[1])
    run(sys.argv[1])
