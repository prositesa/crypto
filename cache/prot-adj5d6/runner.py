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
    assert tuple(selectors) == ('tests/unit/execution/test_protection.py::test_adjustment_data_port_retains_the_actual_command_before_cover_or_venue_change', 'tests/unit/execution/test_protection.py::test_adjustment_checkpoint_unknown_never_changes_cover_or_sends_and_keeps_debt', 'tests/unit/execution/test_protection.py::test_adjustment_checkpoint_wait_does_not_renew_the_original_replacement_window', 'tests/unit/execution/test_protection.py::test_looser_stop_is_refused_under_refuse_and_nothing_is_sent', 'tests/unit/execution/test_protection.py::test_looser_stop_without_approval_is_refused_even_when_risk_decides', 'tests/unit/execution/test_protection.py::test_crossed_stop_move_is_refused', 'tests/unit/execution/test_protection.py::test_replace_campaign_tighter_stops_are_placed_verified_then_the_old_canceled', 'tests/unit/execution/test_protection.py::test_tighter_stop_with_coexistence_has_no_gap_and_cancels_the_old_after_verify', 'tests/unit/execution/test_protection.py::test_checkpoint_data_port_observes_actual_cover_before_any_system_write', 'tests/unit/execution/test_protection.py::test_failed_checkpoint_keeps_original_error_and_refuses_before_system_write', 'tests/unit/execution/test_protection_closes.py::test_a_matching_sealed_approval_loosens_the_stop_when_the_risk_chain_decides', 'tests/unit/execution/test_protection_closes.py::test_refuse_policy_refuses_a_looser_stop_even_with_a_matching_sealed_approval')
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
                # The sole parameter-id use is bound to the original actual
                # Linux failure [9] and the repaired literal int(SIGKILL).
                assert selected[2]=='9' and name=='test_v1_exit_preserves_raw_status_and_requires_complete_cleanup'
                assert any(
                    isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='int'
                    and len(n.args)==1 and isinstance(n.args[0],ast.Attribute)
                    and isinstance(n.args[0].value,ast.Name) and n.args[0].value.id=='signal'
                    and n.args[0].attr=='SIGKILL'
                    for n in ast.walk(matches[0])
                ),selector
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
               and summary.get('python')=='3.14.8' and set(outcomes)=={'passed'} and outcomes['passed']==15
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
