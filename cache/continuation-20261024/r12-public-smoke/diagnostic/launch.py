"""One explicitly released failure-only native diagnostic; original evidence is immutable."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / 'runner.py'
ORIGINAL_SHA = 'dc27d08a4a39e29bc498e9685dea65372171e3e7df64ab057142cb84ec1c7f7d'
TRACE_SHA = '937ce59a36d8a94b162cd358be7f8d3333de58248ec5f67ad5fcc2d24e7ccf02'
REVIEW_SHA = '9d261412fd1447ff9f10e56171e883dcbd5be8daf97dce809e2f00165a7f0040'


def original():
    spec = importlib.util.spec_from_file_location('sealed_r12_original_runner', ORIGINAL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    # Verify the actual retained file rather than copying or changing its production setup.
    assert module.pin(ORIGINAL)['sha256'] == ORIGINAL_SHA
    return module


def spec_for(gate, base):
    return gate.ContainerSpec(
        image=base.IMAGE,
        command=gate.inner_command('run', rest=('python', '/diagnostic/trace_cli.py')),
        network=True,
        mounts=(
            gate.source_mount(base.SOURCE), gate.Mount(target=gate.SCRATCH),
            gate.Mount(target='/etc/trader/bootstrap.toml', source=str(base.BOOT), kind='bind', readonly=True),
            gate.Mount(target='/diagnostic/trace_cli.py', source=str(HERE / 'trace_cli.py'), kind='bind', readonly=True),
        ),
        labels=gate._labels('P4-R12-FAILURE-DIAGNOSTIC-59AC', 'run'),
    )


def description(gate, base):
    selected = spec_for(gate, base)
    return json.loads(json.dumps({
        'source_head': base.HEAD, 'source_manifest_sha256': base.MANIFEST_SHA,
        'original_command': base.CLI['check'], 'diagnostic_command': selected.command,
        'image': selected.image, 'platform': selected.platform, 'network': selected.network,
        'user': selected.user, 'memory': gate.MEMORY_LIMIT, 'slots': gate.SLOT_COUNT,
        'timeout_s': gate.PYTEST_TIMEOUT_S,
        'mounts': [{'target': item.target, 'source': item.source, 'kind': item.kind, 'readonly': item.readonly} for item in selected.mounts],
        'create_argv_template': gate.create_args(selected, 'trader-linux-slot-DIAGNOSTIC-PREPARE-ONLY'),
        'child_context': {'cwd': gate.WORK, 'environment': gate.child_environment(gate.TOOLS_ENVIRONMENT), 'install': gate.INSTALL_COMMAND},
        'runner': base.pin(Path(__file__)), 'original_runner': base.pin(ORIGINAL),
        'trace': base.pin(HERE / 'trace_cli.py'), 'source_review': base.pin(HERE / 'source-review.json'),
        'original_actual_red_result': base.pin(HERE.parent / 'runs/check/result.json'),
        'not_original_operator_acceptance_or_timing_weight_proof': True,
        'no_native_resource_clock_limits_source_test_or_exception_policy_changes': True,
    }))


def setup():
    base = original()
    document = base.manifest()
    assert base.pin(HERE / 'trace_cli.py')['sha256'] == TRACE_SHA
    assert base.pin(HERE / 'source-review.json')['sha256'] == REVIEW_SHA
    gate = base.load_gate()
    assert base.inventory(gate) == document['files']
    assert gate.CONTAINER_USER == '1000:1000' and gate.MEMORY_LIMIT == '4g' and gate.SLOT_COUNT == 6
    return base, gate, document


def prepare():
    base, gate, _ = setup()
    path = HERE / 'launch-plan.json'
    base.save(path, description(gate, base))
    print(json.dumps({'status': 'SEALED_FAILURE_ONLY_DIAGNOSTIC_NOT_EXECUTED', 'plan': base.pin(path), 'runner': base.pin(Path(__file__))}))


def execute():
    base, gate, document = setup()
    plan_path = HERE / 'launch-plan.json'
    assert base.read(plan_path) == description(gate, base)
    run = HERE / 'actual'
    run.mkdir(exist_ok=False)
    before = base.inventory(gate)
    assert before == document['files']
    base.save(run / 'source-before.json', {'manifest': base.MANIFEST_SHA, 'files': before})
    inspected = subprocess.run(['docker', 'image', 'inspect', base.IMAGE], capture_output=True, text=True, encoding='utf-8', check=False, timeout=30)
    images = json.loads(inspected.stdout) if inspected.returncode == 0 else []
    assert len(images) == 1 and images[0]['Id'] == base.IMAGE and images[0]['Os'] == 'linux' and images[0]['Architecture'] == 'amd64'
    base.save(run / 'launch.json', {'plan': base.pin(plan_path), 'selected': description(gate, base), 'actual_image': {key: images[0].get(key) for key in ('Id', 'Os', 'Architecture', 'RepoDigests')}})
    outcome, failure = None, None
    start = time.monotonic_ns()
    try:
        outcome = gate.run_container(spec_for(gate, base), run / 'raw.log', gate.PYTEST_TIMEOUT_S, echo=False)
    except BaseException as error:
        failure = type(error).__name__ + ': ' + str(error)
    elapsed = time.monotonic_ns() - start
    after = base.inventory(gate)
    base.save(run / 'source-after.json', {'manifest': base.MANIFEST_SHA, 'files': after})
    assert before == after == document['files']
    raw = (run / 'raw.log').read_bytes() if (run / 'raw.log').is_file() else b''
    prefix = 'R12-FAILURE-DIAGNOSTIC '
    markers = [line[len(prefix):] for line in raw.decode('utf-8', errors='replace').splitlines() if line.startswith(prefix)]
    diagnostic = json.loads(markers[0]) if len(markers) == 1 else None
    if diagnostic is not None:
        base.save(run / 'diagnostic.json', diagnostic)
        for module in diagnostic['actual_loaded_native_modules'].values():
            rel = module['path'].removeprefix('/work/')
            assert module['sha256'] == document['files'][rel]
    inner = None if outcome is None else outcome.result
    step = {} if inner is None else inner.get('steps', {}).get('run', {})
    receipt = {
        'status': 'DIAGNOSTIC_NATIVE_TERMINAL' if outcome is not None else 'DIAGNOSTIC_LAUNCH_INFRA',
        'source_head': base.HEAD, 'source_manifest_sha256': base.MANIFEST_SHA,
        'source_before': base.pin(run / 'source-before.json'), 'source_after': base.pin(run / 'source-after.json'),
        'all_source_files_unchanged': before == after, 'source_files': len(before),
        'plan': base.pin(plan_path), 'runner': base.pin(Path(__file__)),
        'original_failure_result': base.pin(HERE.parent / 'runs/check/result.json'),
        'container': None if outcome is None else outcome.name, 'container_exit': None if outcome is None else outcome.exit_code,
        'timed_out': None if outcome is None else outcome.timed_out, 'launcher_error': failure,
        'native_gate_result': inner, 'actual_diagnostic_cli_exit': step.get('exit'),
        'native_diagnostic_seconds_rounded': step.get('seconds'), 'host_monotonic_elapsed_ns': elapsed,
        'raw_log': base.pin(run / 'raw.log') if raw else None,
        'diagnostic_marker_count': len(markers), 'diagnostic': base.pin(run / 'diagnostic.json') if diagnostic is not None else None,
        'risk_boundary_exceptions': [] if diagnostic is None else diagnostic['risk_boundary_exceptions'],
        'loaded_native_module_origin_count': 0 if diagnostic is None else len(diagnostic['actual_loaded_native_modules']),
        'all_loaded_native_module_hashes_match_immutable_source': diagnostic is not None,
        'bootstrap_after': base.pin(base.BOOT), 'trace_after': base.pin(HERE / 'trace_cli.py'),
        'original_operator_check_remains_exit4_weight_unknown': True,
        'phase4_smoke_acceptance': False, 'diagnostic_timing_or_weight_acceptance': False,
        'no_production_test_gate_default_limit_resource_or_router_changes': True,
    }
    target = run / 'result.json'
    base.save(target, receipt)
    print(json.dumps({'status': receipt['status'], 'result': base.pin(target), 'cli_exit': step.get('exit'), 'container_exit': receipt['container_exit'], 'boundary': receipt['risk_boundary_exceptions'], 'source_unchanged': True}, ensure_ascii=True))
    return step.get('exit') if type(step.get('exit')) is int else 4


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepare', action='store_true')
    group.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    if args.prepare:
        prepare()
    else:
        raise SystemExit(execute())
