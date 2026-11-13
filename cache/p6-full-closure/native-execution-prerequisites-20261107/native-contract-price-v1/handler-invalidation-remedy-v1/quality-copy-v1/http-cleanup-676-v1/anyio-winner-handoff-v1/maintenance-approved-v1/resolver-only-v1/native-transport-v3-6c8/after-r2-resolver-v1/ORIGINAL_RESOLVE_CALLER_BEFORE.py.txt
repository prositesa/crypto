"""Capture one original native resolver after actual ten-file deployment; no installation."""
from pathlib import Path
from types import ModuleType
import hashlib
import json
import re
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
HOST_SHA = '4fcdc3ad3b37beb88322e8bd476731307c6b2db0b44896c5529cd451e9c0a776'
DEPLOY_RELEASE_SHA = 'c0e26a071c59266360a1d79a687497bdb3fa42cdda03e1d06bbcc7afa8b0d929'
ACTION = 'RESOLVE_PACKAGE_LOCK'

def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def put(name, raw):
    assert type(raw) is bytes and len(raw) <= 3 * 1048576
    with io(B / name).open('xb') as f:
        f.write(raw)
    assert io(B / name).read_bytes() == raw
    return digest(raw)

def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8')

def inputs(host, release):
    deploy_release = json.loads(host.pinned(B / 'ROOT_DEPLOY_RELEASE.json', DEPLOY_RELEASE_SHA))
    bound = host.bound_inputs(B / 'BOUND_TRANSPORT.json', deploy_release['binding_sha256'])
    result = json.loads(host.pinned(B / 'ACTUAL_DEPLOY_RESULT.json', release['deploy_result_sha256']))
    assert result['status'] == 'ORIGINAL_TEN_INPUT_DEPLOY_AND_AFTER_IDS_CAPTURED'
    assert result['exit'] == 0 and result['entries_observed'] == 10 and result['source_inputs_still_pinned']
    assert result['release_sha256'] == DEPLOY_RELEASE_SHA
    host.pinned(B / 'ACTUAL_DEPLOY_AFTER.json', result['after_capture_sha256'])
    joined_raw = host.pinned(B / 'JOINED_ENVELOPE.json', result['joined_envelope_sha256'])
    assert digest(joined_raw) == release['joined_envelope_sha256']
    helper = host.load_helper(bound[1])
    joined = helper.envelope(joined_raw.decode('utf-8'), True)
    original = json.loads(bound[3])
    assert set(joined['files']) == set(helper.ASSETS) and len(joined['files']) == 10
    assert {**joined, 'files': {}} == original
    return bound, joined_raw

def run(release_sha):
    path = R / '_wf/codex-01a187fc/run_anyio_original_resolve_once_20261113.py'
    assert Path(__file__) == path
    release_raw = io(B / 'ROOT_RESOLVE_RELEASE.json').read_bytes()
    assert digest(release_raw) == release_sha
    release = json.loads(release_raw)
    assert release['action'] == ACTION and release['status'] == 'RELEASED_UNEXECUTED'
    assert release['driver_sha256'] == digest(io(path).read_bytes())
    host_path = B / 'transport_host_DRAFT.py'
    host_raw = io(host_path).read_bytes()
    assert digest(host_raw) == HOST_SHA == release['host_sha256']
    host = ModuleType('_root_resolve_original_transport')
    host.__file__ = str(host_path)
    exec(compile(host_raw, str(host_path), 'exec'), host.__dict__)
    assert release['source_head'] == host.HEAD
    ack_path = B / 'ROOT_RESOLVE_ACK.json'
    host.validate_ack(json.loads(host.pinned(ack_path, release['ack_sha256'])), release['binding_sha256'], ACTION, release['driver_sha256'])
    binding = json.loads(host.pinned(B / 'ROOT_RESOLVE_BINDING.json', release['binding_sha256']))
    assert binding == {key: release[key] for key in ('source_head', 'deploy_result_sha256', 'joined_envelope_sha256', 'host_sha256')}
    before = inputs(host, release)
    names = ('ACTUAL_RESOLVE_INTENT.json', 'ACTUAL_RESOLVE_RESULT.json', 'ACTUAL_RESOLVE.stdout.bin', 'ACTUAL_RESOLVE.stderr.bin', 'ACTUAL_RESOLVE.json')
    assert all(not io(B / name).exists() for name in names)
    state = {'source_head': release['source_head'], 'action': ACTION, 'one_attempt': True, 'remote_requests': 0, 'status': 'HOLD', 'release_sha256': release_sha, 'driver_sha256': release['driver_sha256']}
    put(names[0], json_bytes(state))
    failure = None
    print('ORIGINAL_NATIVE_RESOLVE_WAITING_FOR_ORIGINAL_MUTEX', flush=True)
    try:
        with host.original_cli(host.pinned(host.CLI, host.CLI_SHA)) as cli:
            original = cli.Host()
            ctx = cli.make_context(R, runner=original.runner, environ=original.environ, home=original.home, system=original.system, create=False, allow_deletions=False)
            assert ctx.repo == R and ctx.common == R / '.git' and ctx.git_dir == R / '.git'
            with cli.held_lock(ctx, 3600.0, break_lock=False):
                assert inputs(host, release) == before
                host.pinned(path, release['driver_sha256'])
                host.pinned(ack_path, release['ack_sha256'])
                manifest = cli.load_manifest(ctx, host.SELECTED)
                assert manifest.host == 'trader@172.31.0.3' and manifest.port == 22 and not manifest.auto_deploy and not manifest.refused
                native = before[0][1]
                joined_raw = before[1]
                command = cli.quote_argv(['python3', '-I', '-B', '-', 'resolve', joined_raw.decode('utf-8')])
                argv = cli.ssh_argv(manifest, ctx.home, command, cli.openssh_tool(ctx, 'ssh'))
                state['remote_requests'] = 1
                done = ctx.runner(argv, env=ctx.env, stdin=native, timeout=660.0)
                assert type(done.code) is int and type(done.out) is bytes and type(done.err) is bytes
                state.update(exit=done.code, stdout_bytes=len(done.out), stderr_bytes=len(done.err))
                state['stdout_sha256'] = put(names[2], done.out)
                state['stderr_sha256'] = put(names[3], done.err)
                helper = host.load_helper(native)
                report = json.loads(done.out)
                state['cleanup_capture_sha256'] = host.validate_cleanup_capture(helper, json.loads(joined_raw), done.out)
                state['native_status'] = report['status']
                state['resolver_exit'] = report['resolver']['exit']
                assert done.code == 0 and done.err == b''
                assert report['status'] == 'GENUINE_NATIVE_RESOLUTION_CAPTURED' and report['resolver']['exit'] == 0
                assert report['data_after'] == json.loads(joined_raw)['data_id']
                assert inputs(host, release) == before
                put(names[4], done.out)
                state['status'] = 'ORIGINAL_NATIVE_RESOLUTION_CAPTURED_NO_INSTALL_OR_CLEANUP'
    except BaseException as error:
        failure = error
        state['failure_type'] = type(error).__name__
        state['status'] = 'HOLD_PRESERVE_ORIGINAL_OUTCOME_AND_OWN_NAMESPACE'
    finally:
        try:
            state['source_inputs_still_pinned'] = inputs(host, release) == before
            assert state['source_inputs_still_pinned']
            host.pinned(path, release['driver_sha256'])
        except BaseException as error:
            state['source_pin_failure_type'] = type(error).__name__
            state['status'] = 'HOLD_PRESERVE_ORIGINAL_OUTCOME_AND_OWN_NAMESPACE'
            if failure is None:
                failure = error
        result_sha = put(names[1], json_bytes(state))
        print('ACTUAL_RESOLVE_RESULT_SHA256', result_sha, flush=True)
        print(json.dumps(state), flush=True)
    if failure is not None:
        raise failure

if __name__ == '__main__':
    assert len(sys.argv) == 2 and re.fullmatch('[0-9a-f]{64}', sys.argv[1])
    run(sys.argv[1])
