"""Root-only original native resolve after actual R2; no install, deploy, bootstrap or cleanup."""
from pathlib import Path
from types import ModuleType
import base64
import hashlib
import json
import re
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
D = B / 'original-deploy-r2-v1'
E = B / 'after-r2-resolver-v1'
CALLER = R / '_wf/codex-01a187fc/run_anyio_after_r2_resolve_once_20261113.py'
HEAD = '6c8fe9bc8b31f61f87768e94b0069b0bd38a5519'
HOST_SHA = '9283139c561a0264aaab680cdc1059e8161945799d25e1a6cdf4c346f64fc0fd'
ACTION = 'RESOLVE_PACKAGE_LOCK'
SCOPE = 'ONE_ORIGINAL_RESOLVE_AFTER_R2_NO_INSTALL_ADOPTION_CLEANUP_OR_ROLE_ACTION'
FIXED_INPUTS = {'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ROOT_TERMINAL_HANDOVER.json': '284e5571b9cd1bf67104db653b1fe27d882352a8e1ba31f94734dff0b7f93d16', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ACTUAL_DEPLOY_RESULT.json': '628e1138964576a3e260247f738830652fba14561f465df61b9a28e3d9d1242f', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ACTUAL_DEPLOY_AFTER.json': 'a01802bb86c7937af84f8db323425bd3b991bd5352584b46c50583f813100a58', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/JOINED_ENVELOPE.json': '7addbbae21528dc6d2ee606dabe2843f7c1778332b76d460409abc20dfc8ccc5', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ROOT_DEPLOY_RELEASE.json': '48b70923f65d034e50e8ef7bc952b40a5c7ee06f6eb5677a9a7761f2ba47d878', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/BOUND_TRANSPORT.json': '735c520b427ca0adc98f49edb6a690198f51f8a560a812e732f67d4f2f694681', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ROOT_DEPLOY_ACK.json': '96a39713316e0d8035ec35e2b576b1348cb445463721b5f6f0d9900399d39ce4', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ROOT_P5_PACKET_ACK.json': 'd221e4d000aef88bcfa6975e789a550461f4c3f6bb1f9a8d7f5c58ef82821748', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ROOT_BOUND_PREPARATION.json': '36f8cbeae1eec8363b033dcbcc7bad87cd44c977c0ca085a440a08b7af1bb0d0', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/LOCAL_CONTROLS.json': 'd95c4a806a6cfb74a7e3ad60cae88dc9e86ad3809a31bed16ea2d0823e9bf34c', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ROOT_CURRENT_MODEL20_RESULT.json': '6587ada05c8760c22d56f5b70097bfc710fc6a27c5f1fdf9fbfe88d845374da6', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/review/R2_V2_INDEPENDENT_SOURCE_REVIEW.json': '8f19606f4e9eadef2297da8d49fcca687b7c1f243b8e4bd4aae0a6a2a2d9f96a', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/original-deploy-r2-v1/ACTUAL_DEPLOY_INTENT.json': '1ac55b0fd531f7372adea1aa338b47b49e67edd78a568bf1ca3e1270a95d1e95', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/ACTUAL_DEPLOY_INTENT_C186.json': 'a2f7901082071c0a3ca84967c27255fd7e42558bfaf9d8bf2d5c38b461a57524', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/ROOT_DEPLOY_RELEASE_C186.json': 'f0afc27791104d57239dc226f0f0b310d8cfe4a4eab5e3d8168ced4f4c5f5f44', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/continuation-recovery-v1/ACTUAL_READONLY_RECOVERY_RESULT.json': '96d525d6a3cb3ca55121dc0e05be3a164ec885823a36e604514bd6a6b371989b', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/continuation-recovery-v1/ACTUAL_READONLY_RECOVERY.stdout.bin': 'fbb65d8bcbfe56387699c7e06d992405aaa3f768f572d4dad3d686da649d13b6', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/ROOT_SOURCE_QUALIFICATION.json': 'fcafe83cb6e14c9cb3caee65d87a10904b25ec7a4e0a0d1377b83fd5132ce4fc', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/ROOT_INTEGRATED_SOURCE_REVIEW.json': 'dcb283acd88d8f86590d0e28222ab38fe8f27e9ecb08f815ebceecfde3adc31d', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/source-evidence/current_default_pregate.json': '1dd7b75de9cbb63df22014b4ba99558a2276e68e913b2946400564501870bf8d', '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/source-evidence/current_full_11_affected.json': '8d85d343c914372d80b3c85464e816987835d905aa9f891b9fbbf71f006465d5', '.cache/p6-full-closure/sync-deploy-longpath-20261113/cwd-remedy/ROOT_CLI_QUALIFICATION.json': '1f5fcdfe0b532ee8bc9d2b8b5b35e8bcb10aea980d45b3b68402c8024e814044'}
ORIGINAL_ABSENT = (
    'ACTUAL_DEPLOY_RESULT_C186.json', 'ACTUAL_DEPLOY_AFTER_C186.json',
    'ACTUAL_DEPLOY_PREFLIGHT_C186.stdout.bin', 'ACTUAL_DEPLOY_PREFLIGHT_C186.stderr.bin',
    'JOINED_ENVELOPE_C186.json',
)
OUTPUT_NAMES = (
    'ACTUAL_RESOLVE_INTENT.json', 'ACTUAL_RESOLVE_RESULT.json',
    'ACTUAL_RESOLVE.stdout.bin', 'ACTUAL_RESOLVE.stderr.bin', 'ACTUAL_RESOLVE.json',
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
    """Pure metadata rendering only; a returned DATA object creates no release or intent."""
    assert type(driver_sha) is str and re.fullmatch('[0-9a-f]{64}', driver_sha)
    return {
        'format': 'root.anyio-after-r2-resolver-binding.v1',
        'source_head': HEAD, 'action': ACTION, 'scope': SCOPE,
        'driver_sha256': driver_sha, 'host_sha256': HOST_SHA,
        'fixed_input_sha256': FIXED_INPUTS,
    }


def r2_inputs(host):
    """Authenticate retained receipts and actual original after records, never synthesize IDs."""
    fixed = {name: host.pinned(R / name, sha) for name, sha in FIXED_INPUTS.items()}
    def get(name):
        return json.loads(fixed[(B / name).relative_to(R).as_posix()])
    deploy_release = get('original-deploy-r2-v1/ROOT_DEPLOY_RELEASE.json')
    assert deploy_release['source_head'] == HEAD and deploy_release['host_sha256'] == HOST_SHA
    bound = host.bound_inputs(D / 'BOUND_TRANSPORT.json', deploy_release['binding_sha256'])
    result = get('original-deploy-r2-v1/ACTUAL_DEPLOY_RESULT.json')
    assert result['status'] == 'ORIGINAL_TEN_INPUT_DEPLOY_AND_AFTER_IDS_CAPTURED'
    assert result['exit'] == 0 and result['entries_observed'] == 10 and result['source_inputs_still_pinned'] is True
    assert result['source_head'] == HEAD and result['host_sha256'] == HOST_SHA
    assert result['release_sha256'] == digest(fixed[(D / 'ROOT_DEPLOY_RELEASE.json').relative_to(R).as_posix()])
    assert result['binding_sha256'] == deploy_release['binding_sha256']
    helper = host.load_helper(bound[1])
    joined_raw = host.pinned(D / 'JOINED_ENVELOPE.json', result['joined_envelope_sha256'])
    joined = helper.envelope(joined_raw.decode('utf-8'), True)
    assert set(joined['files']) == set(helper.ASSETS) and len(joined['files']) == 10
    assert {**joined, 'files': {}} == json.loads(bound[3])
    after_raw = host.pinned(D / 'ACTUAL_DEPLOY_AFTER.json', result['after_capture_sha256'])
    after = json.loads(after_raw)
    assert set(after) == {'format', 'source_head', 'after', 'original_exception_type'}
    assert after['format'] == 'anyio.original-after-capture.v1' and after['source_head'] == HEAD
    assert after['original_exception_type'] is None and len(after['after']) == 10
    seen = {}
    for row in after['after']:
        assert set(row) == {'name', 'failure_type', 'code', 'stdout_b64', 'stderr_b64'}
        assert row['code'] == 0 and row['failure_type'] is None and row['stderr_b64'] == ''
        record_raw = base64.b64decode(row['stdout_b64'], validate=True)
        assert len(record_raw) <= 8192
        record = json.loads(record_raw)
        assert set(record) == {'format', 'source_head', 'name', 'id', 'sha256', 'data_after'}
        name = row['name']
        assert name in helper.ASSETS and name not in seen
        assert record['format'] == 'anyio.after-file.v1' and record['source_head'] == HEAD
        assert record['name'] == name and record['sha256'] == helper.ASSETS[name]['sha256']
        assert record['id'] == joined['files'][name] and record['data_after'] == joined['data_id']
        seen[name] = {'sha256': record['sha256'], 'identity': record['id'], 'after_code': 0}
    assert set(seen) == set(helper.ASSETS)
    handover = get('original-deploy-r2-v1/ROOT_TERMINAL_HANDOVER.json')
    assert handover['source_head'] == HEAD and handover['root_driver_terminal_exit'] == 0
    assert handover['status'] == 'R2_TEN_INPUT_DEPLOY_NATIVE_AFTER_CHECKS_VERIFIED_HANDOVER_TO_P5_ONLY'
    assert handover['entries'] == seen
    assert handover['raw_sha256']['ACTUAL_DEPLOY_RESULT.json'] == digest(fixed[(D / 'ACTUAL_DEPLOY_RESULT.json').relative_to(R).as_posix()])
    assert handover['raw_sha256']['ACTUAL_DEPLOY_AFTER.json'] == digest(after_raw)
    assert handover['raw_sha256']['JOINED_ENVELOPE.json'] == digest(joined_raw)
    assert result['preflight_exit'] == 0
    for stream in ('stdout', 'stderr'):
        host.pinned(D / ('ACTUAL_DEPLOY_PREFLIGHT.' + stream + '.bin'), result['preflight_' + stream + '_sha256'])
    models = get('original-deploy-r2-v1/ROOT_CURRENT_MODEL20_RESULT.json')
    controls = get('original-deploy-r2-v1/LOCAL_CONTROLS.json')
    assert controls['actual_model_result_sha256'] == deploy_release['current_models_sha256']
    assert controls['carrier_source_head'] == models['head'] and controls['host_sha256'] == HOST_SHA
    assert models['exit'] == 0 and models['outcomes'] == {'passed': 20} and models['deselected'] == 0
    assert models['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and models['included_RAW_and_all_metadata_before_after_exact'] is True
    assert models['machine'] == 'x86_64' and models['python'] == '3.14.8' and models['failures'] == [] and models['skips'] == {}
    qualification = json.loads(fixed['.cache/p6-full-closure/sync-deploy-longpath-20261113/cwd-remedy/ROOT_CLI_QUALIFICATION.json'])
    assert qualification['status'] == 'QUALIFIED_ORIGINAL_DEVELOPMENT_DEPLOY_IO_ONLY'
    assert digest(fixed['.cache/p6-full-closure/sync-deploy-longpath-20261113/cwd-remedy/ROOT_CLI_QUALIFICATION.json']) == deploy_release['cli_qualification_sha256']
    host.pinned(host.CLI, host.CLI_SHA)
    packet = get('original-deploy-r2-v1/ROOT_BOUND_PREPARATION.json')
    p5ack = get('original-deploy-r2-v1/ROOT_P5_PACKET_ACK.json')
    assert p5ack['packet_sha256'] == digest(fixed[(D / 'ROOT_BOUND_PREPARATION.json').relative_to(R).as_posix()])
    assert packet['binding_sha256'] == deploy_release['binding_sha256'] == p5ack['binding_sha256']
    assert packet['ack_sha256'] == deploy_release['ack_sha256'] == p5ack['ack_metadata_sha256']
    host.validate_ack(get('original-deploy-r2-v1/ROOT_DEPLOY_ACK.json'), deploy_release['binding_sha256'], 'DEPLOY_TEN_INPUTS', HOST_SHA)
    recovery = get('continuation-recovery-v1/ACTUAL_READONLY_RECOVERY_RESULT.json')
    recovery_output = get('continuation-recovery-v1/ACTUAL_READONLY_RECOVERY.stdout.bin')
    assert recovery['status'] == 'CURRENT_EMPTY_TASK_AND_ORIGINAL_RUNNER_OBSERVED_ONLY'
    assert recovery['original_operation_status'] == result['prior_c186_outcome'] == 'UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE'
    assert recovery_output['runner_before'] == recovery_output['runner_after'] == {k: joined[k] for k in ('runs_id', 'runner_lock_id')}
    # These are retained DATA, not a fresh after-R2 lock observation. Original resolve
    # itself reopens, fstats and flocks the full original lock BEFORE child launch.
    assert all(not io(B / name).exists() for name in ORIGINAL_ABSENT)
    return bound, joined_raw, fixed


def release_inputs(host, release, release_raw):
    """Pin Root's later actual review and manual census; no executable PID-absence claim."""
    assert io(E / 'ROOT_RESOLVE_RELEASE.json').read_bytes() == release_raw
    binding_raw = host.pinned(E / 'ROOT_RESOLVE_BINDING.json', release['binding_sha256'])
    assert json.loads(binding_raw) == required_binding(release['driver_sha256'])
    ack_raw = host.pinned(E / 'ROOT_RESOLVE_ACK.json', release['ack_sha256'])
    host.validate_ack(json.loads(ack_raw), release['binding_sha256'], ACTION, release['driver_sha256'])
    review_raw = host.pinned(E / 'ROOT_RESOLVE_CALLER_SOURCE_REVIEW.json', release['review_sha256'])
    review = json.loads(review_raw)
    assert review == {
        'format': 'root.anyio-after-r2-resolver-source-review.v1',
        'status': 'CLOSED0_SOURCE_ONLY', 'source_head': HEAD,
        'driver_sha256': release['driver_sha256'], 'host_sha256': HOST_SHA,
        'binding_sha256': release['binding_sha256'],
    }
    census_raw = host.pinned(E / 'ROOT_FRESH_LOCAL_CENSUS.json', release['fresh_local_census_sha256'])
    assert len(census_raw) <= 1048576
    census = json.loads(census_raw)
    assert set(census) == {
        'format', 'status', 'observed_utc', 'source_head', 'driver_sha256',
        'original_c186_intent_sha256', 'r2_intent_sha256', 'current_native_operation',
        'matching_original_continuations', 'unresolved_opaque_python', 'native_ssh_continuations',
        'raw_observation_sha256',
    }
    assert census['format'] == 'root.anyio-after-r2-resolver-local-census.v1'
    assert census['status'] == 'NO_MATCHING_OR_UNRESOLVED_OPAQUE_CONTINUATION_OBSERVED'
    assert type(census['observed_utc']) is str and census['observed_utc']
    assert census['source_head'] == HEAD and census['driver_sha256'] == release['driver_sha256']
    assert census['original_c186_intent_sha256'] == FIXED_INPUTS[(B / 'ACTUAL_DEPLOY_INTENT_C186.json').relative_to(R).as_posix()]
    assert census['r2_intent_sha256'] == FIXED_INPUTS[(D / 'ACTUAL_DEPLOY_INTENT.json').relative_to(R).as_posix()]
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
    release_raw = io(E / 'ROOT_RESOLVE_RELEASE.json').read_bytes()
    assert digest(release_raw) == release_sha
    release = json.loads(release_raw)
    assert type(release) is dict and set(release) == RELEASE_KEYS
    assert release['format'] == 'root.anyio-after-r2-resolver-release.v1'
    assert release['source_head'] == HEAD and release['action'] == ACTION
    assert release['status'] == 'RELEASED_UNEXECUTED' and release['scope'] == SCOPE
    assert release['one_attempt'] is True and release['driver_sha256'] == digest(io(CALLER).read_bytes())
    for key in ('driver_sha256', 'host_sha256', 'binding_sha256', 'ack_sha256', 'review_sha256', 'fresh_local_census_sha256'):
        assert type(release[key]) is str and re.fullmatch('[0-9a-f]{64}', release[key])
    host_path = D / 'transport_host_R2_DRAFT.py'
    host_raw = io(host_path).read_bytes()
    assert digest(host_raw) == HOST_SHA == release['host_sha256']
    host = ModuleType('_root_after_r2_original_resolve')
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
        'r2_deploy_result_sha256': FIXED_INPUTS[(D / 'ACTUAL_DEPLOY_RESULT.json').relative_to(R).as_posix()],
        'prior_c186_outcome': 'UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE',
    }
    put(OUTPUT_NAMES[0], json_bytes(state))
    capture = {}
    operation_failure = None
    result_sha = None
    print('ORIGINAL_NATIVE_RESOLVE_WAITING_FOR_ORIGINAL_MUTEX', flush=True)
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
                command = cli.quote_argv(['python3', '-I', '-B', '-', 'resolve', joined_raw.decode('utf-8')])
                argv = cli.ssh_argv(manifest, ctx.home, command, cli.openssh_tool(ctx, 'ssh'))
                state['remote_requests'] = 1
                done = ctx.runner(argv, env=ctx.env, stdin=native, timeout=660.0)
                capture['resolve'] = done
                assert type(done.code) is int and type(done.out) is bytes and type(done.err) is bytes
                state.update(exit=done.code, stdout_bytes=len(done.out), stderr_bytes=len(done.err))
                helper = host.load_helper(native)
                report = json.loads(done.out)
                state['cleanup_capture_sha256'] = host.validate_cleanup_capture(helper, json.loads(joined_raw), done.out)
                state['native_status'] = report['status']
                state['resolver_exit'] = report['resolver']['exit']
                assert done.code == 0 and done.err == b''
                assert report['status'] == 'GENUINE_NATIVE_RESOLUTION_CAPTURED' and report['resolver']['exit'] == 0
                assert report['data_after'] == json.loads(joined_raw)['data_id']
                assert r2_inputs(host) == before
                capture['validated_report'] = done.out
                state['status'] = 'ORIGINAL_NATIVE_RESOLUTION_CAPTURED_NO_INSTALL_OR_CLEANUP'
    except BaseException as failure:
        operation_failure = failure
        state['failure_type'] = type(failure).__name__
        state['status'] = 'HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
    finally:
        try:
            done = capture.get('resolve')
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
        print('ACTUAL_RESOLVE_RESULT_SHA256', result_sha, flush=True)
        print(json.dumps(state), flush=True)
    if operation_failure is not None:
        raise operation_failure


if __name__ == '__main__':
    assert len(sys.argv) == 2 and re.fullmatch('[0-9a-f]{64}', sys.argv[1])
    run(sys.argv[1])
