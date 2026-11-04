from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
import time

ROOT=Path('C:/Users/NSDAA/CRYPTO')
IMAGE='trader-linux-test:c4c2f8cdce5c'
EXPECTED_IMAGE='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def image_id():return subprocess.check_output(['docker','image','inspect',IMAGE,'--format','{{.Id}}'],cwd=ROOT,encoding='utf-8').strip()
target=Path(sys.argv[1]);label=sys.argv[2];source=target/'source';manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'))
def identity():
    failures=[n for n,pin in manifest['files'].items() if not (source/n).is_file() or sha(source/n)!=pin]
    if sha(target/'frozen.zip')!=manifest['archive_sha256']:failures.append('ZIP')
    return failures
assert not identity() and image_id()==EXPECTED_IMAGE
# Spellings/new literal parametrizations are validated against frozen AST without
# importing tests. The official gate retains its exact allowed target-only skip.
for name in sys.argv[3:]:
    p=source/name;assert p.is_file();tree=ast.parse(p.read_text(encoding='utf-8'))
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            try:names=ast.literal_eval(n.args[0])
            except (ValueError,TypeError):continue
            assert 'request' not in ([v.strip() for v in names.split(',')] if isinstance(names,str) else names)
receipt_path=target/(label+'-full-result.json');log=target/(label+'-full.log');assert not receipt_path.exists() and not log.exists()
wrapper_pin=sha(Path(__file__));before_image=image_id();record={k:v for k,v in manifest.items() if k!='files'}
command=[sys.executable,'-I','-B',str(source/'scripts/linux_gate.py'),'pytest','--leg','B','--label',label,'--','--tb=short']
record.update(state='RUNNING',qualified=False,whole_phase_closed=False,label=label,argv=command,wrapper_sha256=wrapper_pin,image_before=before_image)
receipt_path.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'state':'RUNNING','label':label,'source':manifest['head'],'files':manifest['file_count']}),flush=True)
started=time.perf_counter()
with log.open('w',encoding='utf-8') as stream:completed=subprocess.run(command,cwd=source,stdout=stream,stderr=subprocess.STDOUT,check=False)
after=identity();after_image=image_id();runs=sorted((source/'.cache/linux-gate'/label).glob('run-*/summary.json'));summary=json.loads(runs[-1].read_text(encoding='utf-8')) if runs else {}
qualified=completed.returncode==0 and not after and after_image==before_image and wrapper_pin==sha(Path(__file__)) and summary.get('verdict')=='GREEN'
report=summary.get('steps',{}).get('pytest-B',{}).get('report',{})
qualified=qualified and report.get('outcomes')=={'passed': 46285, 'skipped': 1} and report.get('failures')==[] and report.get('deselected')==0 and report.get('skips')=={'router-target only: the SafeBox SI5 latency acceptance (si-design PLAN 4.4) is judged on trader-test, not on a laptop Docker leg': 1} and report.get('skip_ids')=={'router-target only: the SafeBox SI5 latency acceptance (si-design PLAN 4.4) is judged on trader-test, not on a laptop Docker leg': ['tests/safebox/gate/test_si5c_system.py::test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999']}
record.update(state='FULL_NATIVE_LEG_B_PASS_ONLY' if qualified else 'RED_OR_UNQUALIFIED',qualified=qualified,exit=completed.returncode,seconds=time.perf_counter()-started,after=after,image_after=after_image,summary=summary,log_sha256=sha(log),source_ZIP_wrapper_image_held=not after and after_image==before_image and wrapper_pin==sha(Path(__file__)))
receipt_path.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:record[k] for k in ('state','qualified','exit','seconds','log_sha256')}),flush=True);print(log.read_text(encoding='utf-8')[-5000:],flush=True)
raise SystemExit(0 if qualified else 1)
