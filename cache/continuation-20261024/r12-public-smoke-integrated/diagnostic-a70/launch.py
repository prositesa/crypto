"""Prepare one root-released A70 failure-only diagnostic using the exact reviewed trace937ce59.

No public operator acceptance, timing/weight donation, source/default/resource change or retry.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'runner.py'
BASE_SHA = '139f4c93993a9f9884fdf9a3cc0d5c38c2bb164807777fee35be7c02dee1dd71'
ORIGINAL_PLAN = HERE.parent / 'runs/P4-R12-PUBLIC-A70/launch-plan.json'
ORIGINAL_PLAN_SHA = '76d98560c08daf59a138d979c5087699df91af3087ae4606fdfada869d9607d0'
ORIGINAL_RESULT = ORIGINAL_PLAN.parent / 'actual/result.json'
ORIGINAL_RESULT_SHA = '21b5e34471f65e34b804498509d3bca40e5d5596126d62952e733b86fffae7b6'
TRACE = HERE.parents[1] / 'r12-public-smoke/diagnostic/trace_cli.py'
TRACE_SHA = '937ce59a36d8a94b162cd358be7f8d3333de58248ec5f67ad5fcc2d24e7ccf02'
LABEL = 'P4-R12-FAILURE-DIAGNOSTIC-A70'


def base_runner():
    spec = importlib.util.spec_from_file_location('reviewed_integrated_public_runner', BASE)
    assert spec is not None and spec.loader is not None
    base = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = base
    spec.loader.exec_module(base)
    assert base.pin(BASE)['sha256'] == BASE_SHA
    return base


def setup():
    base = base_runner()
    assert base.pin(ORIGINAL_PLAN)['sha256'] == ORIGINAL_PLAN_SHA
    assert base.pin(ORIGINAL_RESULT)['sha256'] == ORIGINAL_RESULT_SHA
    assert base.pin(TRACE)['sha256'] == TRACE_SHA
    plan = base.read(ORIGINAL_PLAN)
    archive, manifest = base.bound_archive(Path(plan['archive']), plan['source_head'], plan['manifest']['sha256'], plan['archive_sha256'])
    source = archive / 'source'
    gate = base.gate_for(source)
    assert base.describe(gate, source, plan['label']) == plan['spec']
    assert base.inventory(gate, source) == manifest['files']
    assert base.fresh_budget_source_proof(source) == plan['fresh_budget_source_proof']
    return base, gate, source, manifest


def spec_for(gate, base, source):
    return gate.ContainerSpec(
        image=base.IMAGE,
        command=gate.inner_command('run', rest=('python', '/diagnostic/trace_cli.py')),
        network=True,
        mounts=(
            gate.source_mount(source), gate.Mount(target=gate.SCRATCH),
            gate.Mount(target='/etc/trader/bootstrap.toml', source=str(base.BOOT), kind='bind', readonly=True),
            gate.Mount(target='/diagnostic/trace_cli.py', source=str(TRACE), kind='bind', readonly=True),
        ),
        labels=gate._labels(LABEL, 'run'),
    )


def description(gate, base, source, manifest):
    selected = spec_for(gate, base, source)
    return json.loads(json.dumps({
        'status': 'FAILURE_ONLY_A70_TRACE_SEALED_NOT_EXECUTED_ROOT_REVIEW_REQUIRED',
        'source_head': manifest['head'], 'source_files': len(manifest['files']),
        'original_operator_plan': base.pin(ORIGINAL_PLAN), 'original_operator_RED': base.pin(ORIGINAL_RESULT),
        'base_runner': base.pin(BASE), 'diagnostic_launcher': base.pin(Path(__file__)),
        'exact_existing_trace': base.pin(TRACE), 'bootstrap': base.pin(base.BOOT),
        'image': selected.image, 'platform': selected.platform, 'user': selected.user,
        'memory': gate.MEMORY_LIMIT, 'slots': gate.SLOT_COUNT, 'timeout_s': gate.PYTEST_TIMEOUT_S,
        'network': selected.network, 'command': selected.command, 'actual_CLI_module_argv_via_runpy': base.CLI,
        'mounts': [{'target': item.target, 'source': item.source, 'kind': item.kind, 'readonly': item.readonly} for item in selected.mounts],
        'create_argv_template': gate.create_args(selected, 'trader-linux-slot-DIAGNOSTIC-PREPARE-ONLY'),
        'child_context': {'cwd': gate.WORK, 'environment': gate.child_environment(gate.TOOLS_ENVIRONMENT), 'install': gate.INSTALL_COMMAND},
        'observer_delta': 'Exactly unchanged937ce59 trace: runpy CLI with same argv, native ValueError/ValidationError exception-only metadata, static literal messages only, no frame locals/headers/config/response bodies; extra readonly trace file bind. No other source/default/resource/clock/limit/exception-policy changes.',
        'not_operator_run_acceptance_or_timing_weight_evidence': True,
        'retained_original': 'A70 exact operator CLI4 ValueError119.4s/no verdict/no weight staysRED and unchanged. Diagnostic may encounter a different native failure; report actual data without guessing the cause.',
        'native_or_network_runs_during_preparation': 0,
    }))


def prepare():
    base, gate, source, manifest = setup()
    plan = description(gate, base, source, manifest)
    target = HERE / 'launch-plan.json'
    base.save(target, plan)
    comparison = {
        'status': 'ONLY_REVIEWED_DIAGNOSTIC_DELTAS_PREPARED',
        'original_plan': base.pin(ORIGINAL_PLAN), 'diagnostic_plan': base.pin(target),
        'source_bootstrap_image_platform_UID_memory_slots_timeout_unchanged': True,
        'command_delta': {'before': base.read(ORIGINAL_PLAN)['spec']['native_inner_command'], 'after': plan['command']},
        'additional_readonly_mount': plan['mounts'][-1],
        'trace_bytes_unchanged_from_reviewed_937ce59': True,
        'no_observer_expansion_no_tracked_changes_no_network': True,
    }
    base.save(HERE / 'operator-to-diagnostic-delta.json', comparison)
    print(json.dumps({'plan': base.pin(target), 'delta': base.pin(HERE / 'operator-to-diagnostic-delta.json'), 'launcher': base.pin(Path(__file__)), 'trace': base.pin(TRACE), 'source_files': len(manifest['files']), 'network_runs': 0}))


def execute():
    base, gate, source, manifest = setup()
    plan_path = HERE / 'launch-plan.json'
    assert base.read(plan_path) == description(gate, base, source, manifest)
    run = HERE / 'actual'
    run.mkdir(exist_ok=False)
    before = base.inventory(gate, source)
    base.save(run / 'source-before.json', {'files': before, 'source_head': manifest['head']})
    inspected = subprocess.run(['docker', 'image', 'inspect', base.IMAGE], capture_output=True, text=True, encoding='utf-8', check=False, timeout=30)
    images = json.loads(inspected.stdout) if inspected.returncode == 0 else []
    assert len(images) == 1 and images[0]['Id'] == base.IMAGE and images[0]['Os'] == 'linux' and images[0]['Architecture'] == 'amd64'
    base.save(run / 'launch.json', {'plan': base.pin(plan_path), 'actual_image': {key: images[0].get(key) for key in ('Id', 'Os', 'Architecture', 'RepoDigests')}, 'diagnostic_only_root_release_external': True})
    outcome, failure = None, None
    started = time.monotonic_ns()
    try:
        outcome = gate.run_container(spec_for(gate, base, source), run / 'raw.log', gate.PYTEST_TIMEOUT_S, echo=False)
    except BaseException as error:
        failure = type(error).__name__ + ': ' + str(error)
    elapsed = time.monotonic_ns() - started
    after = base.inventory(gate, source)
    base.save(run / 'source-after.json', {'files': after, 'source_head': manifest['head']})
    raw = (run / 'raw.log').read_bytes() if (run / 'raw.log').is_file() else b''
    prefix = 'R12-FAILURE-DIAGNOSTIC '
    markers = [line[len(prefix):] for line in raw.decode('utf-8', errors='replace').splitlines() if line.startswith(prefix)]
    diagnostic = json.loads(markers[0]) if len(markers) == 1 else None
    if diagnostic is not None:
        base.save(run / 'diagnostic.json', diagnostic)
        for entry in diagnostic['actual_loaded_native_modules'].values():
            assert entry['sha256'] == manifest['files'][entry['path'].removeprefix('/work/')]
    inner = None if outcome is None else outcome.result
    step = {} if inner is None else inner.get('steps', {}).get('run', {})
    receipt = {
        'status': 'A70_FAILURE_ONLY_DIAGNOSTIC_TERMINAL' if outcome is not None else 'DIAGNOSTIC_LAUNCH_INFRA',
        'source_head': manifest['head'], 'source_files': len(before),
        'source_before': base.pin(run / 'source-before.json'), 'source_after': base.pin(run / 'source-after.json'),
        'all_immutable_files_unchanged': before == after == manifest['files'],
        'plan': base.pin(plan_path), 'launcher': base.pin(Path(__file__)), 'trace_after': base.pin(TRACE),
        'bootstrap_after': base.pin(base.BOOT), 'original_operator_result': base.pin(ORIGINAL_RESULT),
        'container': None if outcome is None else outcome.name, 'container_exit': None if outcome is None else outcome.exit_code,
        'timed_out': None if outcome is None else outcome.timed_out, 'launcher_error': failure,
        'native_gate_result': inner, 'actual_diagnostic_exit': step.get('exit'),
        'native_diagnostic_seconds_rounded': step.get('seconds'), 'host_monotonic_elapsed_ns': elapsed,
        'raw': base.pin(run / 'raw.log') if raw else None, 'diagnostic_marker_count': len(markers),
        'diagnostic': base.pin(run / 'diagnostic.json') if diagnostic is not None else None,
        'risk_boundary_exceptions': [] if diagnostic is None else diagnostic['risk_boundary_exceptions'],
        'exception_counts': None if diagnostic is None else diagnostic['exception_counts'],
        'actual_loaded_native_origins': 0 if diagnostic is None else len(diagnostic['actual_loaded_native_modules']),
        'all_actual_loaded_native_module_hashes_match_A70': diagnostic is not None,
        'operator_weight_and_timing_credit': False, 'operator_EXIT4_weightUNKNOWN_unchanged': True,
        'phase4_acceptance': False, 'limits_replays': 0,
        'no_tracked_source_default_limit_clock_resource_or_exception_policy_changes': True,
    }
    target = run / 'result.json'
    base.save(target, receipt)
    assert receipt['all_immutable_files_unchanged']
    assert base.pin(ORIGINAL_RESULT)['sha256'] == ORIGINAL_RESULT_SHA
    assert base.pin(TRACE)['sha256'] == TRACE_SHA
    print(json.dumps({'result': base.pin(target), 'diagnostic_exit': step.get('exit'), 'boundary': receipt['risk_boundary_exceptions'], 'counts': receipt['exception_counts'], 'source_unchanged': True}))
    return step.get('exit') if type(step.get('exit')) is int else 4


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('prepare', 'execute'))
    args = parser.parse_args()
    if args.mode == 'prepare':
        prepare()
    else:
        raise SystemExit(execute())
