"""Prepare/execute exactly one released keyless public CHECK against an explicit immutable archive.

Preparation performs only cache/source reads and the unchanged gate module's host-side setup.
No original59ac evidence, tracked source, credentials, defaults, clocks or resources are changed.
The actual child command is unwrapped; there is no trace, runpy, sitecustomize or test injection.
"""
import argparse
import ast
import hashlib
import importlib.util
import json
from decimal import Decimal
from pathlib import Path
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ARCHIVES = ROOT / '.cache/continuation-20261024/linux-archives'
ORIGINAL = ROOT / '.cache/continuation-20261024/r12-public-smoke'
BOOT = ORIGINAL / 'preparation/bootstrap.public.toml'
BOOT_SHA = '646dfc6711285bf281581481cbd54f0bc961ed75ebd03bdc771f5561a4c6ae19'
ORIGINAL_PLAN_SHA = 'd8de57c853b3005b0fe7f1bfd46ce7a65fdf5e46f0d6d7916375655af2918f54'
GATE_SHA = 'a01f90bc9b835033b50db3c74d33c92b1b4328fad7a0983bac1c122fe34ecc24'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
CLI = ('python', '-m', 'trader.admin.ctl', 'risk', 'check', '--intent', 'tests/integration/risk/data/intent_btc_long.json')
INTENT = CLI[-1]
OLD_SOURCE = ARCHIVES / 'P4-INDEP-BASELINE/source'
OLD_MANIFEST_SHA = '734ca39ea3440ba233c93efc56ed031593c0514b081596baf92f2dd8f8660d86'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open('xb') as stream:
        stream.write((json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))


def bootstrap_authority():
    assert pin(BOOT)['sha256'] == BOOT_SHA
    old_path = ORIGINAL / 'preparation/launch-plan-v2.json'
    assert pin(old_path)['sha256'] == ORIGINAL_PLAN_SHA
    old = read(old_path)
    assert old['bootstrap']['sha256'] == BOOT_SHA
    return old


def bound_archive(path, head, manifest_sha, archive_sha):
    selected = path.resolve()
    assert selected.is_relative_to(ARCHIVES.resolve())
    assert selected.parent != selected and re.fullmatch('[0-9a-f]{40}', head)
    assert all(re.fullmatch('[0-9a-f]{64}', item) for item in (manifest_sha, archive_sha))
    assert pin(selected / 'manifest.json')['sha256'] == manifest_sha
    document = read(selected / 'manifest.json')
    assert document['head'] == head
    assert sha((selected / 'source.zip').read_bytes()) == document['archive_sha256'] == archive_sha
    assert document['files']['scripts/linux_gate.py'] == GATE_SHA
    old = bootstrap_authority()
    assert document['files'][INTENT] == old['source_module_file_pins'][INTENT]
    return selected, document


def gate_for(source):
    file = source / 'scripts/linux_gate.py'
    assert pin(file)['sha256'] == GATE_SHA
    spec = importlib.util.spec_from_file_location('integrated_sealed_native_linux_gate', file)
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    assert gate.CONTAINER_USER == '1000:1000' and gate.MEMORY_LIMIT == '4g'
    assert gate.SLOT_COUNT == 6 and gate.PYTEST_TIMEOUT_S == 7200
    return gate


def inventory(gate, source):
    files = {}
    for folder, directories, names in source.walk():
        directories[:] = sorted(set(directories) - gate.PRUNED_DIRECTORIES)
        for name in sorted(names):
            file = folder / name
            assert file.is_file() and not file.is_symlink()
            files[file.relative_to(source).as_posix()] = sha(file.read_bytes())
    return files


def ast_function(source, rel, name):
    module = ast.parse((source / rel).read_bytes())
    found = [node for node in module.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
    assert len(found) == 1
    return ast.dump(found[0], include_attributes=False)


def fresh_budget_source_proof(source):
    old_manifest_path = OLD_SOURCE.parent / 'manifest.json'
    assert pin(old_manifest_path)['sha256'] == OLD_MANIFEST_SHA
    old_manifest = read(old_manifest_path)
    selected = (
        ('src/trader/admin/ctl/risk_wiring.py', 'public_resources'),
        ('src/trader/adapters/binance/adapter.py', 'default_budgets'),
        ('src/trader/admin/ctl/risk.py', '_check'),
        ('src/trader/admin/ctl/risk.py', 'main'),
    )
    for rel, _ in selected:
        assert pin(OLD_SOURCE / rel)['sha256'] == old_manifest['files'][rel]
    equality = {rel + '::' + name: ast_function(source, rel, name) == ast_function(OLD_SOURCE, rel, name) for rel, name in selected}
    assert all(equality.values())
    return {
        'fresh_process_and_default_public_resource_construction': True,
        'unchanged_reviewed_factory_and_real_CLI_consumer_AST': equality,
        'meaning': 'The exact native command creates its own public_resources/default_budgets inside this fresh process. No prior pool, fake resources or donated counter is supplied.',
        'metric_point': 'The product prints the native FUTURES pool lifetime_charged_weight after hub/resource teardown. The separately pinned source proof is mandatory.',
    }



def lifetime_metric_source_proof(source):
    proof_path = HERE / 'source-proof.json'
    proof = read(proof_path)
    assert proof['status'] == 'ROOT_BOUND_NATIVE_LIFETIME_METRIC_AFTER_TEARDOWN'
    assert proof['post_teardown_lifetime_metric'] is True
    assert proof['source_head'] == read(source.parent / 'manifest.json')['head']
    assert proof['native_focused_evidence']
    for rel, digest in proof['source_file_pins'].items():
        assert pin(source / rel)['sha256'] == digest
    for entry in proof['native_focused_evidence']:
        path = Path(entry['path']).resolve()
        assert path.is_relative_to(ROOT / '.cache/continuation-20261024')
        assert pin(path)['sha256'] == entry['sha256']
    return {'proof': pin(proof_path), **proof}


def container_spec(gate, source, label):
    return gate.ContainerSpec(
        image=IMAGE,
        command=gate.inner_command('run', rest=CLI),
        network=True,
        mounts=(
            gate.source_mount(source), gate.Mount(target=gate.SCRATCH),
            gate.Mount(target='/etc/trader/bootstrap.toml', source=str(BOOT), kind='bind', readonly=True),
        ),
        labels=gate._labels(label, 'run'),
    )


def describe(gate, source, label):
    selected = container_spec(gate, source, label)
    return json.loads(json.dumps({
        'actual_cli_argv': CLI, 'native_inner_command': selected.command,
        'image': selected.image, 'platform': selected.platform, 'network': selected.network,
        'user': selected.user, 'memory': gate.MEMORY_LIMIT, 'slots': gate.SLOT_COUNT,
        'timeout_s': gate.PYTEST_TIMEOUT_S,
        'mounts': [{'target': item.target, 'source': item.source, 'kind': item.kind, 'readonly': item.readonly} for item in selected.mounts],
        'create_argv_template': gate.create_args(selected, 'trader-linux-slot-PREPARE-ONLY'),
        'child_context': {'cwd': gate.WORK, 'environment': gate.child_environment(gate.TOOLS_ENVIRONMENT), 'install': gate.INSTALL_COMMAND},
    }))


def template():
    bootstrap_authority()
    document = {
        'status': 'PARAMETERIZED_CHECK_RUNNER_PREPARED_ARCHIVE_NOT_BOUND_NO_NETWORK',
        'runner': pin(Path(__file__)), 'bootstrap': pin(BOOT), 'image': IMAGE, 'gate_sha256': GATE_SHA,
        'required_prepare_arguments': ['--archive', '--expect-head', '--expect-manifest', '--expect-zip', '--label'],
        'actual_command': CLI, 'limits_replays': 0, 'diagnostic_trace_or_resource_injection': False,
        'execution_requires_root_release_after_clock_and_lifetime_native_controls_and_integrated_archive_pins': True,
        'source_gate_defaults_limits_or_credential_changes': 0,
        'weight_policy': 'Native lifetime metric only after verified source proof and hub/resource teardown. Duration does not truncate the observation. Missing printed metric is UNKNOWN, never0.',
    }
    path = HERE / 'template-v2.json'
    save(path, document)
    print(json.dumps({'template': pin(path), 'runner': document['runner'], 'network_runs': 0}))


def prepare(args):
    archive, manifest = bound_archive(Path(args.archive), args.expect_head, args.expect_manifest, args.expect_zip)
    source = archive / 'source'
    gate = gate_for(source)
    actual = inventory(gate, source)
    assert actual == manifest['files']
    assert re.fullmatch('[A-Z0-9][A-Z0-9_-]{0,63}', args.label)
    run = HERE / 'runs' / args.label
    run.mkdir(parents=True, exist_ok=False)
    rels = (
        'scripts/linux_gate.py', 'src/trader/admin/ctl/risk.py', 'src/trader/admin/ctl/risk_wiring.py',
        'src/trader/admin/ctl/risk_render.py', 'src/trader/admin/ctl/exit_codes.py',
        'src/trader/admin/ctl/virtual_account.py', 'src/trader/adapters/binance/adapter.py',
        'src/trader/adapters/binance/budget.py', 'src/trader/config/bootstrap.py',
        'src/trader/config/keys.py', 'src/trader/config/settings.py', INTENT,
    )
    plan = {
        'status': 'ARCHIVE_BOUND_SEALED_CHECK_NOT_EXECUTED_ROOT_RELEASE_REQUIRED',
        'runner': pin(Path(__file__)), 'label': args.label, 'archive': str(archive),
        'source_head': args.expect_head, 'manifest': pin(archive / 'manifest.json'),
        'archive_sha256': args.expect_zip, 'source_file_count': len(actual),
        'bootstrap': pin(BOOT), 'normal_gate_sha256': GATE_SHA, 'spec': describe(gate, source, args.label),
        'source_module_file_pins': {rel: actual[rel] for rel in rels},
        'fresh_budget_source_proof': fresh_budget_source_proof(source),
        'lifetime_metric_source_proof': lifetime_metric_source_proof(source),
        'provisioning_delta': 'Exactly one unchanged reviewed public bootstrap readonly bind beyond normal source+anonymousscratch mounts. Same native inner_command, pinned image/platform/UID/memory/slots/timeout/offline install; outer linux_gate run parser lacks this bootstrap bind. No claim of identical unprovisioned outer argv.',
        'actual_module_origin_limit': 'The unwrapped python -m CLI exports no sys.modules. Source/file hashes, full snapshot counts, editable-install context and actual native gate result are captured. In-process module origins are NOT fabricated or donated from earlier diagnostic/test runs.',
        'bootstrap_validation_scope': 'Secret-free bootstrap bytes are unchanged from prior reviewed actual CLI runs and original parser/default-settings validation. This preparation imports no project runtime/config module; the integrated actual CLI itself will parse it against integrated sources.',
        'weight_policy': 'Native printed FUTURES lifetime_charged_weight is sampled after hub/resource teardown, from a fresh pool. It records successful admissions minus once-only proved-never-sent refunds even beyond60s. Mandatory source and focused native evidence pins are bound separately. No metric means UNKNOWN, never0.',
        'original59ac_evidence_unchanged': True, 'phase4_acceptance': False,
        'native_tests_or_network_during_preparation': 0,
    }
    path = run / 'launch-plan.json'
    save(path, plan)
    print(json.dumps({'status': plan['status'], 'plan': pin(path), 'source_files': len(actual)}))


def execute(args):
    plan_path = Path(args.plan).resolve()
    assert plan_path.is_relative_to((HERE / 'runs').resolve()) and plan_path.name == 'launch-plan.json'
    plan = read(plan_path)
    assert plan['runner']['sha256'] == pin(Path(__file__))['sha256']
    archive, manifest = bound_archive(Path(plan['archive']), plan['source_head'], plan['manifest']['sha256'], plan['archive_sha256'])
    source = archive / 'source'
    gate = gate_for(source)
    assert describe(gate, source, plan['label']) == plan['spec']
    assert fresh_budget_source_proof(source) == plan['fresh_budget_source_proof']
    assert lifetime_metric_source_proof(source) == plan['lifetime_metric_source_proof']
    actual = plan_path.parent / 'actual'
    actual.mkdir(exist_ok=False)
    before = inventory(gate, source)
    assert before == manifest['files']
    save(actual / 'source-before.json', {'manifest': plan['manifest']['sha256'], 'files': before})
    inspected = subprocess.run(['docker', 'image', 'inspect', IMAGE], capture_output=True, text=True, encoding='utf-8', check=False, timeout=30)
    images = json.loads(inspected.stdout) if inspected.returncode == 0 else []
    if len(images) != 1 or images[0].get('Id') != IMAGE or images[0].get('Os') != 'linux' or images[0].get('Architecture') != 'amd64':
        save(actual / 'prelaunch-infra.json', {'status': 'IMAGE_PREFLIGHT_INFRA_NO_CONTAINER_OR_NETWORK', 'docker_exit': inspected.returncode, 'source_before': pin(actual / 'source-before.json'), 'plan': pin(plan_path), 'native_executions': 0})
        raise RuntimeError('pinned native image preflight did not pass; no automatic retry')
    save(actual / 'launch.json', {'plan': pin(plan_path), 'selected': describe(gate, source, plan['label']), 'actual_image': {key: images[0].get(key) for key in ('Id', 'Os', 'Architecture', 'RepoDigests')}, 'root_release_is_external_authority': True})
    outcome, failure = None, None
    start = time.monotonic_ns()
    try:
        outcome = gate.run_container(container_spec(gate, source, plan['label']), actual / 'raw.log', gate.PYTEST_TIMEOUT_S, echo=False)
    except BaseException as error:
        failure = type(error).__name__ + ': ' + str(error)
    elapsed = time.monotonic_ns() - start
    after = inventory(gate, source)
    save(actual / 'source-after.json', {'manifest': plan['manifest']['sha256'], 'files': after})
    raw_path = actual / 'raw.log'
    raw = raw_path.read_bytes() if raw_path.is_file() else b''
    weights = re.findall(r'^request weight used: ([0-9]+)\s*$', raw.decode('utf-8', errors='replace'), re.MULTILINE)
    own = int(weights[0]) if len(weights) == 1 else None
    inner = None if outcome is None else outcome.result
    steps = {} if inner is None else inner.get('steps', {})
    step = steps.get('run', {})
    seconds = step.get('seconds')
    native_upper = None if type(seconds) not in (int, float) else Decimal(str(seconds)) + Decimal('0.1')
    fresh_under60 = native_upper is not None and Decimal(0) <= native_upper < Decimal(60)
    whole_supported = own is not None and plan['lifetime_metric_source_proof']['post_teardown_lifetime_metric']
    snapshot_count = steps.get('snapshot', {}).get('files')
    receipt = {
        'status': 'EXACT_PUBLIC_CHECK_TERMINAL' if outcome is not None else 'PUBLIC_CHECK_LAUNCH_INFRA',
        'source_head': plan['source_head'], 'manifest': plan['manifest'], 'source_files': len(before),
        'source_before': pin(actual / 'source-before.json'), 'source_after': pin(actual / 'source-after.json'),
        'all_source_files_unchanged': before == after == manifest['files'],
        'native_snapshot_count': snapshot_count, 'native_snapshot_count_matches_manifest': snapshot_count == len(before),
        'plan': pin(plan_path), 'runner': pin(Path(__file__)), 'bootstrap_after': pin(BOOT),
        'actual_command': CLI, 'actual_native_gate_result': inner,
        'container': None if outcome is None else outcome.name, 'container_exit': None if outcome is None else outcome.exit_code,
        'timed_out': None if outcome is None else outcome.timed_out, 'launcher_error': failure,
        'actual_cli_exit': step.get('exit'), 'native_cli_seconds_rounded': seconds,
        'native_cli_duration_conservative_upper_s': None if native_upper is None else str(native_upper),
        'host_monotonic_elapsed_ns_including_slot_setup_install': elapsed,
        'raw_log': pin(raw_path) if raw_path.is_file() else None, 'raw_is_ASCII': all(byte < 128 for byte in raw),
        'printed_lifetime_charged_weight': own, 'weight_lines': weights,
        'fresh_pool_source_proof': plan['fresh_budget_source_proof'],
        'lifetime_metric_source_proof': plan['lifetime_metric_source_proof'],
        'native_duration_upper_below60s': fresh_under60,
        'whole_run_cumulative_weight_supported': whole_supported,
        'whole_run_cumulative_weight': own if whole_supported else None,
        'whole_run_below40_supported': own < 40 if whole_supported else None,
        'missing_metric_is_UNKNOWN_never_zero': own is None,
        'weight_scope': 'Actual product native lifetime_charged_weight: admitted weights minus once-only proved-never-sent refunds, sampled after hub/resource teardown. No injected counter, trace, donated number or quota changes.',
        'exact_unwrapped_child_module_origins_not_exported': True,
        'source_module_file_pin_provenance': 'Full immutable source hash before/after plus actual gate snapshot/editable install/cwd/env. This is not a fabricated sys.modules proof.',
        'actual_no_verdict_exit4_preserved_no_exit_normalization': True,
        'agent_executed_real_command': True, 'user_personally_accepted_phase': False,
        'limits_replays': 0, 'diagnostic_trace_or_resource_clock_default_limit_changes': 0,
        'original59ac_runs_unchanged': True, 'phase4_complete': False,
    }
    target = actual / 'result.json'
    save(target, receipt)
    assert receipt['all_source_files_unchanged'] and pin(BOOT)['sha256'] == BOOT_SHA
    print(json.dumps({'status': receipt['status'], 'result': pin(target), 'cli_exit': step.get('exit'), 'container_exit': receipt['container_exit'], 'lifetime_charged_weight': own, 'whole_run_below40_supported': receipt['whole_run_below40_supported'], 'source_unchanged': True}))
    return step.get('exit') if type(step.get('exit')) is int else 4


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    commands.add_parser('template')
    prepare_parser = commands.add_parser('prepare')
    prepare_parser.add_argument('--archive', required=True)
    prepare_parser.add_argument('--expect-head', required=True)
    prepare_parser.add_argument('--expect-manifest', required=True)
    prepare_parser.add_argument('--expect-zip', required=True)
    prepare_parser.add_argument('--label', required=True)
    execute_parser = commands.add_parser('execute')
    execute_parser.add_argument('--plan', required=True)
    args = parser.parse_args()
    if args.mode == 'template':
        template()
    elif args.mode == 'prepare':
        prepare(args)
    else:
        raise SystemExit(execute(args))
