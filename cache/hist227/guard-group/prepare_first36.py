from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

q = Path(__file__).parent / 'first36'
q.mkdir(exist_ok=False)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
assert not subprocess.check_output(['git', 'status', '--porcelain'])
subprocess.run(['git', 'archive', '--format=zip', '--output=' + str(q / 'current.zip'), head], check=True)
oids = {}
for row in subprocess.check_output(['git', 'ls-tree', '-r', '-z', head]).split(b'\0'):
    if row:
        meta, p = row.split(b'\t')
        mode, kind, oid = meta.decode().split()
        assert kind == 'blob' and mode in ('100644', '100755')
        oids[p.decode()] = oid
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
with zipfile.ZipFile(q / 'current.zip') as z:
    manifest = {p: hashlib.sha256(z.read(p)).hexdigest() for p in oids}
f = dict(head=head, source_zip_sha256=sha(q / 'current.zip'), git_blob_oids=oids, manifest=manifest)
(q / 'CURRENT_FREEZE.json').write_text(json.dumps(f, indent=2) + '\n', encoding='utf-8')
selectors = (
    'tests/unit/execution/test_guard_group.py',
    'tests/unit/execution/test_guard_jobs.py::test_work_snapshot_retains_popped_batch_until_original_run_completes',
    'tests/unit/execution/test_guard_jobs.py::test_work_snapshot_cancellation_keeps_current_and_unstarted_original_jobs',
    'tests/unit/execution/test_guard_jobs.py::test_work_snapshot_late_original_completion_stays_active_until_task_retires',
    'tests/unit/execution/test_guard_jobs.py::test_work_snapshot_original_fault_retry_and_exhaustion_remain_visible',
    'tests/unit/execution/test_guard_jobs.py::test_repeated_poll_fault_retains_one_exact_work_without_losing_distinct_task',
    'tests/unit/execution/test_guard_jobs.py::test_protective_modules_never_import_risk_or_the_engine_composition[guard.py]',
    'tests/unit/execution/test_guard_jobs.py::test_no_bulk_cancel_dead_man_or_margin_add_path[guard.py]',
    'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[E12R-G03]',
    'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[E12R-G03]',
)
s = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/raf49/run_failed_once.py').read_text(encoding='utf-8')
a, b = s.index('W = Path('), s.index('\ndef sha')
header = '\n'.join([
    'W = Path(' + repr(str(Path.cwd())) + ')',
    'OUTER = ' + repr(head),
    "IMAGE = 'trader-linux-test:c4c2f8cdce5c'",
    "IMAGE_ID = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'",
    'INPUTS = ' + repr({'remedy': ('CURRENT_FREEZE.json', sha(q / 'CURRENT_FREEZE.json'), 'current.zip', f['source_zip_sha256'], head)}),
    'REMEDY_SELECTORS = ' + repr(selectors),
    "STAGES = (('remedy','g','P5-GUARD-GROUP-E9F-NEW27-AFFECTED9-X86',REMEDY_SELECTORS,36),)",
]) + '\n'
s = s[:a] + header + s[b:]
a, b = s.index('def selectors_preflight('), s.index('\ndef run_stage')
s = s[:a] + '''def selectors_preflight(archive, selectors, expected):
    assert selectors == REMEDY_SELECTORS and expected == 36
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
''' + s[b:]
s = s.replace('Causal/negative/new-history component only; no full gate/Root/native epoch/factory/deployment/phase acceptance.',
              'First new Guard group27 plus concretely affected9 only; no old32 cohort replay, native factory, ARM, full gate or phase acceptance.')
compile(s, 'caller', 'exec')
(q / 'run_first36_once.py').write_text(s, encoding='utf-8')
print(head, len(manifest), f['source_zip_sha256'])
