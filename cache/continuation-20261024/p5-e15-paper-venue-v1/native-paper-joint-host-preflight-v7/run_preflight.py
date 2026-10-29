from pathlib import Path
from hashlib import sha256
import asyncio
import importlib
import inspect
import itertools
import json
import subprocess
import sys
import time
import traceback

APP = Path('C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO')
OUT = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p5-e15-paper-venue-v1/native-paper-joint-host-preflight-v7')
MODULES = ('test_paper_native_context', 'test_paper_native_boundaries', 'test_paper_native_engine_context', 'test_r11_context_v2')
LEGACY_AFFECTED = {'test_all_twenty_v1_definition_asts_remain_exactly_the_pre_v2_baseline', 'test_absent_settlement_keeps_literal_pre_repair_v1_and_v2_context_bytes'}
NATIVE_ONLY = {'test_actual_reader_captures_one_native_full_store_cut'}

def snapshot():
    return {p.relative_to(APP).as_posix(): sha256(p.read_bytes()).hexdigest() for root in ('src', 'tests', 'scripts', 'tools') for p in (APP / root).rglob('*.py')} | {'pyproject.toml': sha256((APP / 'pyproject.toml').read_bytes()).hexdigest()}

def save(name, value):
    (OUT / name).write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))

before = snapshot()
prior = json.loads((OUT.parent / 'native-paper-joint-host-preflight-v2/source-before.json').read_text(encoding='utf-8'))
changed_since_whole = sorted(n for n in before.keys() | prior.keys() if before.get(n) != prior.get(n))
save('source-before.json', before)
results = {'qualification': 'HOST_AUTHORING_PREFLIGHT_ONLY_NOT_ORIGINAL_LINUX_PYTEST_OR_PHASE_ACCEPTANCE', 'python': sys.version, 'steps': [], 'controls': [], 'native_only_required_unrun': sorted(NATIVE_ONLY), 'root_native_fixture_note': 'Host calls same Root calculation body with original pure domain source; actual Store fixture remains required in governed Linux.'}
try:
    prior_result = json.loads((OUT.parent / 'native-paper-joint-host-preflight-v6/result.json').read_text(encoding='utf-8'))
    prior_source = json.loads((OUT.parent / 'native-paper-joint-host-preflight-v6/source-before.json').read_text(encoding='utf-8'))
    delta = sorted(n for n in before.keys() | prior_source.keys() if before.get(n) != prior_source.get(n))
    expected_delta = sorted(('tests/unit/risk/test_paper_native_context.py', 'tests/unit/risk/test_paper_native_inputs.py', 'src/trader_domain/risk_intent.py', 'tests/unit/risk/test_native_client_reference.py'))
    if delta != expected_delta or not prior_result['source_identity_held'] or prior_result['passed_controls'] != 1:
        raise RuntimeError('cannot reuse prior checks on unqualified changed inputs')
    repair_dir = OUT.parent / 'native-paper-context-h1-v1/two-instrument-fixture-source-v1'
    proof_path = repair_dir / 'source-ready-and-retention-proof.json'
    review_path = repair_dir / 'independent-batch-source-review-by-si4.json'
    static_path = repair_dir / 'authoring-static-final.json'
    required = ((proof_path, 'd8e295235a18c10b9cbd939ee7c5132832d40df0cde6a28bddb6d2be0d38a132'), (review_path, '32a009930ddb72a4ed2a0288d6c90431b2b698df50667970c44d3f55b902df6e'), (static_path, '2ce18bfa0bf622645df853690c5eb7dfa2bd5c960e31217b924248e8438de8d4'))
    if any(sha256(path.read_bytes()).hexdigest() != expected for path, expected in required):
        raise RuntimeError('complete two-fixture proof/review/static identity mismatch')
    proof = json.loads(proof_path.read_text(encoding='utf-8'))
    if any(before[name] != pin for group in ('source_pins', 'all20_product_pins_held') for name, pin in proof[group].items()):
        raise RuntimeError('complete source snapshot does not match reviewed two-fixture batch')
    static = json.loads(static_path.read_text(encoding='utf-8'))
    if any(row['exit'] != 0 for row in static['checks']):
        raise RuntimeError('current two-test strict static not GREEN')
    cid_static_path = OUT.parent / 'dependency-native-cid-union-f3e0-v1/combined-CID-two-file-static.json'
    if sha256(cid_static_path.read_bytes()).hexdigest() != 'a1da09bceb17ef836a86ed08d69b8feddc00347e0bcbd09b25234866498a53c2':
        raise RuntimeError('combined CID two-file static identity mismatch')
    retained = prior_result['retained_controls'] + [row for row in prior_result['controls'] if row['status'] == 'PASS']
    if len(retained) != 16:
        raise RuntimeError('retained exact sixteen required')
    retained_keys = {(row['selector'], tuple(sorted(row['params'].items()))) for row in retained}
    results['steps'] += [
        {'step': 'whole-strict-from-v2', 'status': 'RETAINED_UNCHANGED1328_INPUTS_PLUS_COMBINED_CID2_AND_CURRENT_TEST2_LOCAL_STRICT_PASSES; optional kwargs preserve old caller typing'},
        {'step': 'sixteen-passing-controls', 'status': 'RETAINED_DEFAULT_INPUT_PATH_PROJECTION_AND_INDEPENDENT_REVIEW; CID predicate preserves old NO_TARGET/legacy bytes; NOT_REEXECUTED'},
    ]
    results['retained_controls'] = retained
    results['qualified_two_fixture_source_review_sha256'] = sha256(review_path.read_bytes()).hexdigest()
    print('RETAINED_WHOLE_STRICT_CID2_TEST2_AND_SIXTEEN_BEGIN_FAILED_UNRUN20', flush=True)
    sys.path[:0] = [str(APP / 'src'), str(APP)]
    import pytest
    from tests.unit.risk.test_paper_native_inputs import paper_native_case
    for short in MODULES:
        module = importlib.import_module('tests.unit.risk.' + short)
        expected = APP / 'tests/unit/risk' / (short + '.py')
        if Path(module.__file__).resolve() != expected.resolve():
            raise RuntimeError('imported test source is not the exact worktree: ' + short)
        functions = [(n, f) for n, f in vars(module).items() if n.startswith('test_') and inspect.isfunction(f) and f.__module__ == module.__name__ and (short != 'test_r11_context_v2' or n in LEGACY_AFFECTED)]
        if short == 'test_r11_context_v2' and {n for n, _ in functions} != LEGACY_AFFECTED:
            raise RuntimeError('affected legacy literal selector missing before execution')
        for name, fn in sorted(functions, key=lambda pair: pair[1].__code__.co_firstlineno):
            if name in NATIVE_ONLY or name == 'test_actual_native_v3_canonical_replay_and_h1_keep_original_sources':
                continue
            if inspect.isgeneratorfunction(fn):
                raise RuntimeError('a generator body cannot be counted as an executed control')
            parameter_rows = [{}]
            for mark in getattr(fn, 'pytestmark', ()):
                if mark.name != 'parametrize':
                    raise RuntimeError('unexpected test mark needs explicit scope disposition: ' + mark.name)
                argnames, argvalues = mark.args[:2]
                argnames = [s.strip() for s in argnames.split(',')] if isinstance(argnames, str) else list(argnames)
                if 'request' in argnames:
                    raise RuntimeError('reserved parametrize name before first functional run')
                expanded = []
                for raw in argvalues:
                    if hasattr(raw, 'values') and hasattr(raw, 'marks'):
                        if raw.marks:
                            raise RuntimeError('parameter marks cannot be silently bypassed')
                        values = raw.values
                    else:
                        values = (raw,) if len(argnames) == 1 else raw
                    if len(values) != len(argnames):
                        raise RuntimeError('literal parameter arity mismatch')
                    for row in parameter_rows:
                        expanded.append(row | dict(zip(argnames, values, strict=True)))
                parameter_rows = expanded
            for params in parameter_rows:
                label = module.__name__ + '::' + name
                item = {'selector': label, 'params': {k: repr(v) for k, v in params.items()}, 'status': 'RUNNING'}
                if (label, tuple(sorted(item['params'].items()))) in retained_keys:
                    continue
                results['controls'].append(item)
                print('CONTROL_BEGIN', label, item['params'], flush=True)
                kwargs = dict(params)
                with pytest.MonkeyPatch.context() as mp:
                    for arg, spec in inspect.signature(fn).parameters.items():
                        if arg in kwargs:
                            continue
                        if arg == 'monkeypatch':
                            kwargs[arg] = mp
                        elif arg == 'native_case':
                            kwargs[arg] = paper_native_case()
                        elif spec.default is not inspect.Parameter.empty:
                            continue
                        else:
                            raise RuntimeError('unhandled actual fixture, do not fabricate: ' + label + ':' + arg)
                    returned = fn(**kwargs)
                    if inspect.isawaitable(returned):
                        asyncio.run(returned)
                item['status'] = 'PASS'
                save('progress.json', results)
                print('CONTROL_PASS', label, flush=True)
    results['status'] = 'HOST_PREFLIGHT_PASS_NOT_NATIVE_ACCEPTANCE'
except BaseException as exc:
    results['status'] = 'FAILED_OR_REFUSED_FAIL_FAST_NO_NATIVE_RELEASE'
    if results['controls'] and results['controls'][-1]['status'] == 'RUNNING':
        results['controls'][-1]['status'] = 'FAIL'
    results['error_type'] = type(exc).__name__
    results['error'] = str(exc)
    results['traceback'] = traceback.format_exc()
finally:
    after = snapshot()
    save('source-after.json', after)
    changed = [n for n in before.keys() | after.keys() if before.get(n) != after.get(n)]
    results['source_identity_held'] = not changed
    results['changed_sources'] = changed
    if changed:
        results['status'] = 'SOURCE_IDENTITY_UNQUALIFIED_NO_NATIVE_RELEASE'
    results['passed_controls'] = sum(x['status'] == 'PASS' for x in results['controls'])
    save('result.json', results)
    print('HOST_PREFLIGHT_RESULT', results['status'], 'FUNCTIONAL_PASS', results['passed_controls'], 'SOURCE_HELD', not changed, flush=True)
    if 'traceback' in results:
        print(results['traceback'], flush=True)
raise SystemExit(0 if results['status'] == 'HOST_PREFLIGHT_PASS_NOT_NATIVE_ACCEPTANCE' else 1)
