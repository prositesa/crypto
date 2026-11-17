"""Prepared tail-only driver. Requires a reviewed immutable completed-input lease."""
from pathlib import Path
import argparse
import csv
import hashlib
import importlib.util
import io
import json

P = Path(__file__).parent.parent
FACTS = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-formal7-preparation-v1/formal-v2')
HELPER_SHA = '07f9e77fa536bac33c9430876af3181858ff39ad26bbad733903f8ed6761b9d6'
CANDIDATE_SHA = '219e747db7683b422d2e4ac6735d913e7ecf4e081b5014d86dbc3263f1eaea77'
JOURNAL_SHA = 'ec1b658ecc1019bf191a519a3f00027b00b175269db3a76b093f8ea0e22ba460'


def revalidate_cached_proofs(module, caches, static_verified, declarations):
    caches, matched, refreshed = dict(caches), 0, []
    for named, prior_proof in sorted(caches.items()):
        path = module.record_path('../../' + named)
        source, _ = module.source_of_pyc(path)
        module.require(prior_proof['source_sha256'] == static_verified.get(source), 'completed cache source identity')
        if module.digest(module.safe_file(path, module.V)) == prior_proof['sha256']:
            matched += 1
            continue
        proof = module.authenticate_pyc(path, module.V, static_verified)
        encoded, size = declarations.get(path, ('', ''))
        if encoded:
            algorithm, expected_pin = encoded.split('=', 1)
            actual_pin = module.base64.urlsafe_b64encode(bytes.fromhex(proof['sha256'])).rstrip(b'=').decode('ascii')
            module.require(algorithm == 'sha256' and actual_pin == expected_pin and module.metadata(path, module.V).st_size == int(size), 'changed cache RECORD mismatch')
        caches[named] = proof
        refreshed.append(named)
    return caches, matched, refreshed


def run(work, output, contract_path, contract_sha):
    helper = P / 'DELEGATED_INPUTS.py'
    if hashlib.sha256(helper.read_bytes()).hexdigest() != HELPER_SHA:
        raise RuntimeError('tail helper identity')
    spec = importlib.util.spec_from_file_location('qualified_delegation_tail', helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw = module.safe_file(contract_path, P)
    module.require(module.digest(raw) == contract_sha, 'tail contract identity')
    contract = json.loads(raw)
    expected = {
        'schema': 'COMPLETED_DISTRIBUTION_TAIL_ONLY_V1',
        'status': 'REVIEWED_COMPLETE_DISTRIBUTION_REUSE_FOR_TAIL',
        'helper_sha256': HELPER_SHA,
        'candidate_sha256': CANDIDATE_SHA,
        'journal_sha256': JOURNAL_SHA,
        'source_head': 'c2a3e78c6dfb3c6cc12811e27e8f2815c8f8362c',
        'source_tree': '51fd0c2a1f18844531e71af71469d5be4ed912fe',
        'all_distribution_nonbytecode_static_inputs_unchanged_since_input_before3': True,
        'worktree': str(work),
    }
    module.require(all(contract.get(key) == value for key, value in expected.items()), 'tail contract scope/lease')
    module.require(isinstance(contract.get('lease_evidence_sha256'), str) and module.re.fullmatch(r'[0-9a-f]{64}', contract['lease_evidence_sha256']), 'tail lease evidence absent')
    module.require(contract.get('driver_sha256') == module.digest(Path(__file__).read_bytes()), 'tail driver identity')
    source_before = (module.git(work, 'rev-parse', 'HEAD').strip(), module.git(work, 'rev-parse', 'HEAD^{tree}').strip())
    module.require(source_before == (expected['source_head'].encode(), expected['source_tree'].encode()), 'tail source identity')
    evidence = FACTS / 'delegated-inputs-rsrc-tail-v1/DISTRIBUTION_COMPLETE_CANDIDATE.json'
    candidate_raw = module.safe_file(evidence, FACTS)
    module.require(module.digest(candidate_raw) == CANDIDATE_SHA, 'completed distribution candidate identity')
    prior = json.loads(candidate_raw)
    journal_raw = module.safe_file(FACTS / 'source-cut-v1/INPUT_BEFORE3.package-progress.jsonl', FACTS)
    module.require(module.digest(journal_raw) == JOURNAL_SHA and prior['journal_sha256'] == JOURNAL_SHA
                   and prior['journal_frames'] == 4078 and prior['terminal']['kind'] == 'DISTRIBUTION_COMPLETE_CAPTURE_REMAINING', 'completed distribution journal identity')
    packages, caches, outside = prior['packages'], prior['compiled_caches'], prior['outside_executed_namespace']
    module.require((len(packages), len(caches), len(outside)) == (61, 1160, 2854), 'completed distribution counts')
    manifest = prior['begin']['data']['record_manifest']
    candidates = module.entries(module.SITE, module.V)
    infos = {path.name: path for path, info in candidates if path.name.endswith('.dist-info')}
    module.require(set(infos) == set(manifest), 'current distribution names changed')
    watched, declarations, static_verified, roots = set(), {}, {}, set()
    for name, info in sorted(infos.items()):
        record_raw = module.safe_file(info / 'RECORD', module.V)
        rows = list(csv.reader(io.StringIO(record_raw.decode('utf-8'))))
        module.require({'record_sha256': module.digest(record_raw), 'rows': len(rows)} == manifest[name], 'current RECORD context changed')
        for row in rows:
            module.require(len(row) == 3, 'malformed current RECORD')
            path = module.record_path(row[0])
            module.metadata(path, module.V)
            watched.add(path)
            declarations[path] = (row[1], row[2])
            if path.is_relative_to(module.SITE):
                roots.add(module.SITE / path.relative_to(module.SITE).parts[0])
        for named, fact in packages[name]['files'].items():
            if fact.get('kind') == 'RECORD_HASHED':
                path = module.record_path('../../' + named)
                static_verified[path] = fact['sha256']
    # Revalidate the finite current cache name set without reading its bodies.
    current_pycs = {path for path in declarations if path.suffix == '.pyc'}
    shared = module.SITE / '__pycache__'
    if not module.absent(shared, module.V): roots.add(shared)
    stack = list(roots)
    while stack:
        path = stack.pop()
        info = module.metadata(path, module.V)
        if module.stat.S_ISDIR(info.st_mode):
            stack.extend(child for child, _ in module.entries(path, module.V))
        elif path.suffix == '.pyc':
            current_pycs.add(path)
        else:
            module.require(path in declarations, 'new unrecorded static distribution input')
    expected_pycs = {module.record_path('../../' + name) for name in set(caches) | set(outside)}
    module.require(current_pycs == expected_pycs, 'current cached bytecode path set changed')
    module.require(all(path in roots or path == shared for path, _ in candidates), 'current distribution root set changed')
    for name in set(caches) | set(outside):
        # These names originated in the pinned full namespace census, including
        # unregistered cached files. Normalize through the guarded RECORD parser.
        path = module.record_path('../../' + name)
        module.metadata(path, module.V)
        watched.add(path)
    before = module.input_metadata_stamp(watched)
    caches, matched, refreshed = revalidate_cached_proofs(module, caches, static_verified, declarations)
    namespace = {'selected_distributions': sorted(name for name in packages if any(name.startswith(prefix + '-') for prefix in module.PACKAGES)),
                 'all_static_distributions': sorted(packages), 'outside_executed_namespace': outside,
                 'completed_journal_sha256': JOURNAL_SHA, 'tail_contract_sha256': contract_sha,
                 'current_cache_sha_matches': matched, 'reauthenticated_current_caches': refreshed}
    module.require(output.is_absolute() and output.is_relative_to(P), 'unowned tail output')
    for part in output.relative_to(P).parts:
        module.component(part)
    module.metadata(output.parent, P)
    module.require(not output.exists(), 'tail output already exists')
    pending = output.with_name(output.stem + '.pending' + output.suffix)
    module.require(not pending.exists(), 'tail pending output already exists')
    module.capture(work, pending, completed_distribution=(packages, caches, namespace))
    module.require(module.input_metadata_stamp(watched) == before, 'completed distribution metadata changed during tail')
    module.require((module.git(work, 'rev-parse', 'HEAD').strip(), module.git(work, 'rev-parse', 'HEAD^{tree}').strip()) == source_before, 'tail source changed')
    pending.rename(output)
    print(json.dumps({'status': 'TAIL_ONLY_COMPLETE', 'output': str(output), 'sha256': module.digest(output.read_bytes()), 'prior_journal_sha256': JOURNAL_SHA}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--worktree', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--contract', type=Path)
    parser.add_argument('--contract-sha256')
    args = parser.parse_args()
    if not args.execute or any(value is None for value in (args.worktree, args.output, args.contract, args.contract_sha256)):
        raise SystemExit('PREPARED ONLY: execute, frozen worktree, new output and reviewed contract required')
    run(args.worktree, args.output, args.contract, args.contract_sha256)
