"""Fixed ordinary x86 history controls. No CLI, Root purpose or full gate."""
from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys
import time
import zipfile

Q = Path(__file__).parent
W = Path('C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-native-guard-group')
OUTER = 'ecfc2912c402a3acbb6784ff1114e5542ed163ef'
IMAGE = 'trader-linux-test:c4c2f8cdce5c'
IMAGE_ID = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
INPUTS = {'remedy': ('CURRENT_FREEZE.json', 'bec79a0df162ff6c6cd67d753babccf4a00988646f68e1f54c3dc6f7d8e475fc', 'current.zip', '526d2040264f37908397458e7bbe3f76ad52b065dce9123f7e8f631eb41db143', 'ecfc2912c402a3acbb6784ff1114e5542ed163ef')}
REMEDY_SELECTORS = ('tests/unit/execution/test_guard_group.py::test_completed_occurrence_reaches_overlap_observer_when_later_handler_is_cancelled', 'tests/unit/execution/test_guard_group.py::test_owner_change_during_handler_refuses_next_original_handler_and_retains_work', 'tests/unit/execution/test_guard_group.py::test_overlapping_primitive_observer_preserves_duplicate_queue_occurrences', 'tests/unit/execution/test_guard_group.py::test_new_occurrence_while_batch_runs_is_executed_once_without_replaying_old_ones', 'tests/unit/execution/test_guard_group.py::test_cancelled_scheduler_waiter_does_not_cancel_or_retire_original_physical_work', 'tests/unit/execution/test_guard_group.py::test_cancelled_physical_batch_retains_every_uncompleted_original_occurrence', 'tests/unit/execution/test_guard_group.py::test_concurrent_group_and_primitive_never_pass_a_claimed_protect_with_lower_work')
STAGES = (('remedy','g','P5-GUARD-GROUP-ECFC-REMEDY7-X86',REMEDY_SELECTORS,7),)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def git(*args):
    return subprocess.check_output(['git', '--no-optional-locks', *args], cwd=W)

def save(path, value):
    path.write_bytes((json.dumps(value, indent=2) + '\n').encode('utf-8'))

def containers(label):
    return subprocess.check_output(['docker', 'ps', '-a', '--filter', 'label=trader.linux-gate.label=' + label, '--format', '{{.ID}} {{.State}}']).decode().strip()

def image():
    return subprocess.check_output(['docker', 'image', 'inspect', IMAGE, '--format', '{{.Id}}']).decode().strip()

def load_inputs():
    result = {}
    for key, (name, digest, archive, zip_digest, head) in INPUTS.items():
        assert sha(Q / name) == digest and sha(Q / archive) == zip_digest
        f = json.loads((Q / name).read_text(encoding='utf-8'))
        assert f['head'] == head and f['source_zip_sha256'] == zip_digest
        actual = {}
        for row in git('ls-tree', '-r', '-z', head).split(b'\0'):
            if row:
                info, rel = row.split(b'\t', 1)
                mode, kind, oid = info.decode().split()
                assert mode in {'100644', '100755'} and kind == 'blob'
                actual[rel.decode()] = oid
        assert actual == f['git_blob_oids'] and set(actual) == set(f['manifest'])
        overlays = f.get('overlays', {})
        if key == 'strict':
            assert overlays == {
                'src/trader/sys/service/control_fallback_codec.py': '6861501a2e1995a7b97347215ff3b196b9af1148f0ac11a8cdf480eaa42760bb',
                'tests/unit/service/test_control_runtime.py': 'c1692b6b35eb0881f13c6670208bb5a85486e2d5ca26ac64aec6a6edb7bff3f9',
            }
            assert f['not_pure_git'] is True
        else:
            assert not overlays
        with zipfile.ZipFile(Q / archive) as z:
            names = [n for n in z.namelist() if not n.endswith('/')]
            assert len(names) == len(set(names)) and set(names) == set(actual)
            for rel, oid in actual.items():
                raw = z.read(rel)
                assert hashlib.sha256(raw).hexdigest() == f['manifest'][rel]
                if rel not in overlays:
                    assert hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == oid
        result[key] = f
    return result

def selectors_preflight(archive, selectors, expected):
    assert selectors == ('tests/unit/execution/test_guard_group.py::test_completed_occurrence_reaches_overlap_observer_when_later_handler_is_cancelled', 'tests/unit/execution/test_guard_group.py::test_owner_change_during_handler_refuses_next_original_handler_and_retains_work', 'tests/unit/execution/test_guard_group.py::test_overlapping_primitive_observer_preserves_duplicate_queue_occurrences', 'tests/unit/execution/test_guard_group.py::test_new_occurrence_while_batch_runs_is_executed_once_without_replaying_old_ones', 'tests/unit/execution/test_guard_group.py::test_cancelled_scheduler_waiter_does_not_cancel_or_retire_original_physical_work', 'tests/unit/execution/test_guard_group.py::test_cancelled_physical_batch_retains_every_uncompleted_original_occurrence', 'tests/unit/execution/test_guard_group.py::test_concurrent_group_and_primitive_never_pass_a_claimed_protect_with_lower_work') and expected == 7
    count = 0
    with zipfile.ZipFile(archive) as z:
        for sel in selectors:
            parts = sel.split('::')
            tree = ast.parse(z.read(parts[0]).decode('utf-8'))
            nodes = [n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')]
            if len(parts) == 2:
                nodes = [n for n in nodes if n.name == parts[1].split('[')[0]]
                assert len(nodes) == 1
            for node in nodes:
                cases = 1
                for dec in node.decorator_list:
                    if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                        names=ast.literal_eval(dec.args[0]);names=names.split(',') if isinstance(names,str) else names
                        assert 'request' not in [x.strip() for x in names]
                        if len(parts)==1 or '[' not in parts[1]:
                            assert isinstance(dec.args[1],(ast.List,ast.Tuple))
                            cases *= len(dec.args[1].elts)
                count += cases
        rows=json.loads(z.read('tests/hardening/h5/rows/protect.json'))
        row=next(x for x in rows if x['id']=='E12R-G03')
        source=z.read('src/trader/execution/guard.py').decode('utf-8')
        assert source.count(row['anchor'])==1
        compile(source.replace(row['anchor'],row['replacement'],1),'actual-global-priority-mutant','exec')
    assert count == expected, count

def run_stage(key, leaf, label, selectors, expected, f, outer, index, index_before, entries_before, caller):
    out = Q / leaf
    out.mkdir(exist_ok=False)
    source = out / 'source'
    source.mkdir()
    with zipfile.ZipFile(Q / INPUTS[key][2]) as z:
        for rel in f['manifest']:
            target = source / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(rel))
    (source / '.git').mkdir()
    (source / '.git/HEAD').write_bytes((f['head'] + '\n').encode())
    assert not containers(label)

    def identity():
        errors = []
        seen = set()
        for p in source.rglob('*'):
            rel = p.relative_to(source).as_posix()
            if rel == '.cache' or rel.startswith('.cache/'):
                continue  # Original runner output only; excluded by its original snapshot.
            info = p.lstat()
            if stat.S_ISLNK(info.st_mode):
                errors.append('symlink:' + rel)
            elif stat.S_ISREG(info.st_mode):
                seen.add(rel)
                if info.st_nlink != 1:
                    errors.append('hardlink:' + rel)
            elif not stat.S_ISDIR(info.st_mode):
                errors.append('special:' + rel)
        if seen != set(f['manifest']) | {'.git/HEAD'}:
            errors.append('source-exact-set')
        for rel, digest in f['manifest'].items():
            if sha(source / rel) != digest:
                errors.append('source:' + rel)
        if (source / '.git/HEAD').read_bytes() != (f['head'] + '\n').encode():
            errors.append('declared-nonGit-header')
        for name, digest, archive, archive_digest, _head in INPUTS.values():
            if sha(Q / name) != digest or sha(Q / archive) != archive_digest:
                errors.append('pinned-input')
        if git('rev-parse', 'HEAD').decode().strip() != OUTER or git('status', '--porcelain'):
            errors.append('outer-head/status')
        if index.read_bytes() != index_before or git('ls-files', '--stage', '-z') != entries_before:
            errors.append('outer-index')
        if {rel: sha(W / rel) for rel in outer} != outer:
            errors.append('outer-ALLphysical')
        if sha(Path(__file__)) != caller:
            errors.append('caller')
        return errors

    before = identity()
    assert not before, before
    command = ['C:/Python314/python.exe', '-I', '-B', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'A', '--label', label, '--', *selectors]
    save(out / 'PLAN.json', {'source_head': f['head'], 'outer_current_head': OUTER, 'source_kind': 'diagnostic_two_file_overlay_not_pureGit' if key == 'strict' else 'actual_historical_Git' if key == 'baseline' else 'current_Git', 'selectors': selectors, 'expected_cases': expected, 'command': command, 'before': before, 'projection': 'Minimal non-Git .git/HEAD is declared metadata; not an inner-Git/source acceptance claim.', 'no_Root_or_phase_authority': True})
    returned = None
    error = None
    started = time.time()
    try:
        with (out / 'run.log').open('wb') as log:
            returned = subprocess.run(command, cwd=source, stdout=log, stderr=subprocess.STDOUT, env=os.environ | {'GIT_OPTIONAL_LOCKS': '0'}).returncode
    except BaseException as original:
        error = original
    finally:
        checks, check_errors = {}, []
        for name, call in [('source', identity), ('image', image), ('own_containers', lambda: containers(label))]:
            try:
                checks[name] = call()
            except BaseException as failure:
                check_errors.append({'check': name, 'error_type': type(failure).__name__})
        summary = None
        paths = list((source / '.cache/linux-gate' / label).glob('run-*/summary.json'))
        try:
            if len(paths) == 1:
                summary = json.loads(paths[0].read_text(encoding='utf-8'))
        except Exception as failure:
            check_errors.append({'check': 'summary', 'error_type': type(failure).__name__})
        report, outcomes = {}, {}
        snapshot_ok = False
        try:
            if type(summary) is not dict:
                raise TypeError('SUMMARY_SHAPE')
            step = summary['steps']['pytest-A']
            report = step['report']
            if type(report) is not dict or set(report) != {'exit_status', 'outcomes', 'deselected', 'failures', 'skips', 'skip_ids'}:
                raise TypeError('REPORT_SHAPE')
            outcomes = report['outcomes']
            if type(outcomes) is not dict or not all(type(v) is int for v in outcomes.values()):
                raise TypeError('OUTCOME_SHAPE')
            if type(report['deselected']) is not int or type(report['skips']) is not dict or type(report['failures']) is not list:
                raise TypeError('REPORT_TYPES')
            if not all(type(row) is dict and type(row.get('id')) is str and type(row.get('kind')) is str and type(row.get('lines')) is list and all(type(line) is str for line in row['lines']) for row in report['failures']):
                raise TypeError('FAILURE_SHAPE')
            snapshot = summary['steps']['snapshot']
            snapshot_ok = snapshot['exit'] == 0 and type(snapshot['files']) is int and snapshot['files'] == len(f['manifest']) and type(snapshot['skipped']) is int and snapshot['skipped'] == 0
        except Exception as failure:
            check_errors.append({'check': 'report-shape', 'error_type': type(failure).__name__})
            report, outcomes = {}, {}
        causal = False
        if key == 'baseline' and not check_errors:
            failures = report.get('failures', [])
            exact = {BASELINE_SELECTORS[0] + '[restore]', BASELINE_SELECTORS[0] + '[go-live]'}
            lines = '\n'.join(line for row in failures for line in row.get('lines', []))
            causal = returned == 1 and summary.get('verdict') == 'RED' and outcomes == {'failed': 2} and {row.get('id') for row in failures} == exact and all(row.get('kind') == 'failed' for row in failures) and 'assert not True' in lines and 'DID NOT RAISE' in lines
        elif key != 'baseline':
            causal = returned == 0 and outcomes == {'passed': expected} and summary is not None and summary.get('verdict') == 'GREEN' and not report.get('failures')
        qualified = error is None and not check_errors and snapshot_ok and checks.get('source') == [] and checks.get('image') == IMAGE_ID and checks.get('own_containers') == '' and report.get('skips') == {} and report.get('deselected') == 0 and causal
        try:
            log_sha = sha(out / 'run.log')
        except Exception as failure:
            check_errors.append({'check': 'log', 'error_type': type(failure).__name__})
            qualified, log_sha = False, None
        result = {'stage': key, 'source_head': f['head'], 'outer_current_head': OUTER, 'not_pure_git': key == 'strict', 'raw_exit': returned, 'error_type': None if error is None else type(error).__name__, 'checks': checks, 'check_errors': check_errors, 'summary_path': str(paths[0]) if len(paths) == 1 else None, 'outcomes': outcomes, 'qualified_bounded_observation': qualified, 'raw_baseline_RED_preserved': key == 'baseline', 'scope': 'R1/R2 new2 plus affected overlap/cancel5 only; no prior9/27 blanket replay, native factory, ARM, full gate or phase acceptance.', 'phase_accepted': False, 'duration_seconds': time.time() - started, 'log_sha256': log_sha}
        save(out / 'RESULT.json', result)
        print(json.dumps(result), flush=True)
    if error is not None:
        raise error
    if not qualified:
        raise RuntimeError('HISTORY_STAGE_UNQUALIFIED:' + key)
    return result

def main():
    if len(sys.argv) != 1:
        raise RuntimeError('NO_CALLER_OPTIONS')
    caller = sha(Path(__file__))
    inputs = load_inputs()
    for key, _leaf, _label, selectors, count in STAGES:
        selectors_preflight(Q / INPUTS[key][2], selectors, count)
    assert git('rev-parse', 'HEAD').decode().strip() == OUTER and not git('status', '--porcelain')
    assert image() == IMAGE_ID
    outer = {rel: sha(W / rel) for rel in inputs['remedy']['manifest']}
    assert outer == inputs['remedy']['manifest']
    index = Path(git('rev-parse', '--git-path', 'index').decode().strip()).resolve()
    index_before = index.read_bytes()
    entries_before = git('ls-files', '--stage', '-z')
    fence = os.open(Q / 'ONE_ATTEMPT_STARTED', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fence)
    results = []
    for key, leaf, label, selectors, count in STAGES:
        results.append(run_stage(key, leaf, label, selectors, count, inputs[key], outer, index, index_before, entries_before, caller))
    save(Q / 'RESULT.json', {'stages': results, 'only_bounded_component_observations': True, 'full_gate_accepted': False, 'phase_accepted': False, 'caller_sha256': caller})
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
