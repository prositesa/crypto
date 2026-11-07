from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess
import sys
import time
import zipfile

ROOT = Path('C:/Users/NSDAA/CRYPTO')
IMAGE = 'trader-linux-test:c4c2f8cdce5c'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def output(cwd, *args):
    return subprocess.check_output(args, cwd=cwd, encoding='utf-8').strip()


def freeze(work, target):
    head = output(work, 'git', 'rev-parse', 'HEAD')
    status = output(work, 'git', 'status', '--porcelain')
    target.mkdir()
    archive = target / 'frozen.zip'
    source = target / 'source'
    subprocess.run(['git', 'archive', '--format=zip', '--output', str(archive), head], cwd=work, check=True)
    entries = subprocess.check_output(['git', 'ls-tree', '-rz', head], cwd=work).split(b'\0')
    blobs = {}
    for entry in entries:
        if not entry:
            continue
        fields, name = entry.split(b'\t', 1)
        mode, kind, oid = fields.decode('ascii').split()
        assert kind == 'blob' and mode in ('100644', '100755')
        blobs[name.decode('utf-8')] = oid
    source.mkdir()
    with zipfile.ZipFile(archive) as zipped:
        assert zipped.comment.decode('ascii') == head
        files = [i for i in zipped.infolist() if not i.is_dir()]
        assert {i.filename for i in files} == set(blobs)
        for info in files:
            path = (source / info.filename).resolve()
            assert path.is_relative_to(source.resolve())
            data = zipped.read(info)
            assert hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest() == blobs[info.filename]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    manifest = dict(head=head, archive_sha256=sha(archive), file_count=len(blobs),
                    files={n:sha(source/n) for n in sorted(blobs)}, all_git_blobs_match=True,
                    source_basis='committed Git tree only; separately-owned uncommitted files excluded',
                    worktree_status_at_freeze=status)
    (target/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in manifest.items() if k!='files'}),flush=True)


def preflight(source, selectors):
    assert tuple(selectors) == ('tests/unit/execution/test_async_dispatch_uncertainty.py', 'tests/unit/execution/test_async_native_publication.py::test_clock_drift_during_native_claim_keeps_sent_without_handoff_or_o2', 'tests/unit/execution/test_async_native_publication.py::test_system_clock_drift_after_owned_wait_preserves_created_or_sent_truth', 'tests/unit/execution/test_async_slice_lifecycle.py::test_slice_only_clock_drift_after_publication_never_hands_off_that_slice', 'tests/unit/execution/test_async_native_publication.py::test_postpublication_cutoff_or_k3_change_never_sends_and_uses_o2', 'tests/unit/execution/test_engine.py::test_engine_commits_through_the_real_oms_and_native_publication_on_one_store', 'tests/unit/execution/test_engine.py::test_native_claim_full_history_stays_off_loop_and_late_commit_never_hands_off', 'tests/unit/execution/test_engine.py::test_whole_chain_stores_the_face_frame_and_the_real_face_sends_it_once', 'tests/unit/execution/test_execution_tools.py::test_twap_sends_each_slice_once_and_protection_covers_after_each', 'tests/unit/execution/test_async_native_publication.py::test_real_protection_path_awaits_system_tx1_then_tx2_before_one_stop', 'tests/unit/execution/test_async_slice_lifecycle.py::test_public_engine_waits_for_slice_open_and_end_without_duplicate_send', 'tests/unit/execution/test_async_native_publication.py::test_tx1_and_tx2_are_awaited_on_final_record_before_one_real_handoff')
    for selector in selectors:
        name, *parts = selector.split('::')
        path = source/name
        assert path.is_file() and not name.startswith('-'), selector
        parsed = ast.parse(path.read_text(encoding='utf-8'),filename=name)
        scope = parsed.body
        for part in parts:
            selected = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\[([^\[\]]+)\]', part)
            name = selected[1] if selected else part
            matches = [n for n in scope if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
            assert len(matches)==1,selector
            if selected:
                assert selector in (
                    'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[M5-04]',
                    'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[M5-04]',
                    'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[E14R-R12]',
                    'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[E14R-R12]',
                )
                assert selected[2] in ('M5-04','E14R-R12')
                rows=json.loads((source/'tests/hardening/h5/rows/exec.json').read_text(encoding='utf-8'))
                row=next(row for row in rows if row['id']==selected[2])
                assert row['kind']=='RUN'
                module=source/'src'/Path(*row['module'].split('.')).with_suffix('.py')
                text=module.read_text(encoding='utf-8')
                assert text.count(row['anchor'])==1
                compile(text.replace(row['anchor'],row['replacement'],1),str(module),'exec')
            scope=matches[0].body
        for node in ast.walk(parsed):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
                arg=node.args[0] if node.args else next((k.value for k in node.keywords if k.arg=='argnames'),None)
                if isinstance(arg,ast.Constant) and isinstance(arg.value,str):
                    names=[n.strip() for n in arg.value.split(',')]
                elif isinstance(arg,(ast.List,ast.Tuple)):
                    names=[n.value for n in arg.elts if isinstance(n,ast.Constant)]
                else:
                    continue
                assert 'request' not in names,selector


def run(target,label,leg,selectors):
    assert leg in ('A','B')
    source=target/'source'
    manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'))
    def identities():
        return ([n for n,d in manifest['files'].items() if not (source/n).is_file() or sha(source/n)!=d]
                + ([] if sha(target/'frozen.zip')==manifest['archive_sha256'] else ['ZIP']))
    before=identities(); assert not before,before
    preflight(source,selectors)
    image_before=output(ROOT,'docker','image','inspect',IMAGE,'--format','{{.Id}}')
    assert image_before=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    result_path=target/(label+'-result.json'); log=target/(label+'.log')
    assert not result_path.exists() and not log.exists() and not (source/'.cache/linux-gate'/label).exists()
    command=[sys.executable,'-I',str(source/'scripts/linux_gate.py'),'pytest','--leg',leg,'--label',label,'--',*selectors]
    result={k:v for k,v in manifest.items() if k not in ('files',)}
    result.update(state='RUNNING',label=label,leg=leg,selectors=selectors,argv=command,
                  before=before,image_before=image_before,literal_AST_preflight=True,reserved_request_absent=True)
    result_path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(state='RUNNING',label=label,head=manifest['head'],files=manifest['file_count'])),flush=True)
    start=time.perf_counter()
    with log.open('w',encoding='utf-8',newline='\n') as stream:
        completed=subprocess.run(command,cwd=source,stdout=stream,stderr=subprocess.STDOUT,check=False)
    after=identities()
    image_after=output(ROOT,'docker','image','inspect',IMAGE,'--format','{{.Id}}')
    runs=sorted((source/'.cache/linux-gate'/label).glob('run-*/summary.json'))
    summary=json.loads(runs[-1].read_text(encoding='utf-8')) if runs else {}
    report=summary.get('steps',{}).get('pytest-'+leg,{}).get('report',{})
    outcomes=report.get('outcomes',{})
    qualified=(completed.returncode==0 and not after and image_before==image_after
               and summary.get('verdict')=='GREEN' and summary.get('machine')=='x86_64'
               and summary.get('python')=='3.14.8' and set(outcomes)=={'passed'} and outcomes['passed']==27
               and report.get('deselected')==0 and report.get('failures')==[] and report.get('skips')=={}
               and summary.get('steps',{}).get('snapshot',{}).get('files')==manifest['file_count']
               and summary.get('steps',{}).get('snapshot',{}).get('skipped')==0)
    result.update(exit=completed.returncode,seconds=time.perf_counter()-start,after=after,image_after=image_after,
                  summary=summary,qualified=qualified,state='QUALIFIED_FOCUSED_ONLY' if qualified else 'RED_OR_UNQUALIFIED',log_sha256=sha(log))
    result_path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('state','exit','seconds','qualified','log_sha256')}),flush=True)
    print(log.read_text(encoding='utf-8')[-5000:],flush=True)
    raise SystemExit(0 if qualified else 1)


sys.stdout.reconfigure(encoding='utf-8')
mode=sys.argv[1]
if mode=='freeze':
    freeze(Path(sys.argv[2]),Path(sys.argv[3]))
else:
    assert mode=='pytest'
    run(Path(sys.argv[2]),sys.argv[3],sys.argv[4],sys.argv[5:])
