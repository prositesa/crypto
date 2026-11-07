from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

q = Path(__file__).parent / 'r7'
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
selectors = ('tests/unit/execution/test_guard_group.py::test_completed_occurrence_reaches_overlap_observer_when_later_handler_is_cancelled', 'tests/unit/execution/test_guard_group.py::test_owner_change_during_handler_refuses_next_original_handler_and_retains_work', 'tests/unit/execution/test_guard_group.py::test_overlapping_primitive_observer_preserves_duplicate_queue_occurrences', 'tests/unit/execution/test_guard_group.py::test_new_occurrence_while_batch_runs_is_executed_once_without_replaying_old_ones', 'tests/unit/execution/test_guard_group.py::test_cancelled_scheduler_waiter_does_not_cancel_or_retire_original_physical_work', 'tests/unit/execution/test_guard_group.py::test_cancelled_physical_batch_retains_every_uncompleted_original_occurrence', 'tests/unit/execution/test_guard_group.py::test_concurrent_group_and_primitive_never_pass_a_claimed_protect_with_lower_work')

s = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/raf49/run_failed_once.py').read_text(encoding='utf-8')
a, b = s.index('W = Path('), s.index('\ndef sha')
header = '\n'.join([
    'W = Path(' + repr(str(Path.cwd())) + ')',
    'OUTER = ' + repr(head),
    "IMAGE = 'trader-linux-test:c4c2f8cdce5c'",
    "IMAGE_ID = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'",
    'INPUTS = ' + repr({'remedy': ('CURRENT_FREEZE.json', sha(q / 'CURRENT_FREEZE.json'), 'current.zip', f['source_zip_sha256'], head)}),
    'REMEDY_SELECTORS = ' + repr(selectors),
    "STAGES = (('remedy','g','P5-GUARD-GROUP-ECFC-REMEDY7-X86',REMEDY_SELECTORS,7),)",
]) + '\n'
s = s[:a] + header + s[b:]
a, b = s.index('def selectors_preflight('), s.index('\ndef run_stage')
s = s[:a] + '''def selectors_preflight(archive, selectors, expected):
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
''' + s[b:]
s = s.replace('Causal/negative/new-history component only; no full gate/Root/native epoch/factory/deployment/phase acceptance.',
              'R1/R2 new2 plus affected overlap/cancel5 only; no prior9/27 blanket replay, native factory, ARM, full gate or phase acceptance.')
compile(s, 'caller', 'exec')
(q / 'run_remedy7_once.py').write_text(s, encoding='utf-8')
print(head, len(manifest), f['source_zip_sha256'])
