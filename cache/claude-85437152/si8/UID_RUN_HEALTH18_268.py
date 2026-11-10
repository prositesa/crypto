import ast
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');C=Path(__file__).parent;O=C/'health18-268'
F=R/'.claude/worktrees/run-si8-health4-268-pg'
HEAD='2685664bf95d0b73d8c47cb3853c2a33b94f4fa7'
LABEL='DIAG-SI8HEALTH18-2685664B-X86-A'
def git(*args): return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=F)
def identity():
    assert git('rev-parse','--show-object-format').decode().strip()=='sha1'
    assert git('rev-parse','HEAD').decode().strip()==HEAD
    assert not git('status','--porcelain')
    rows=[]
    for item in git('ls-tree','-rz','--full-tree','HEAD').split(b'\0'):
        if not item: continue
        meta,name=item.split(b'\t',1);mode,kind,oid=meta.decode().split();p=F/name.decode('utf-8')
        assert kind=='blob' and mode in ('100644','100755')
        assert not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(F.resolve())
        raw=p.read_bytes();sha=hashlib.sha256(raw).hexdigest()
        assert hashlib.sha1(b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()==oid
        rows.append({'path':name.decode('utf-8'),'mode':mode,'blob':oid,'sha256':sha})
    return rows
assert not O.exists();O.mkdir()
packet=json.loads((C/'ROOT_HEALTH4_FROZEN.json').read_text(encoding='utf-8'))
assert packet['head']==HEAD
scope=[];cases=0
for row in packet['changed_selectors']:
    path,name=row['selector'].split('::')
    tree=ast.parse((F/path).read_text(encoding='utf-8'))
    function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    count=1
    for dec in function.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            names=ast.literal_eval(dec.args[0])
            assert 'request' not in (names.replace(' ','').split(',') if isinstance(names,str) else names)
            count*=len(ast.literal_eval(dec.args[1]))
    assert count==row['AST_literal_cases']
    cases+=count;scope.append(row['selector'])
assert len(scope)==4 and cases==18
before=identity()
wrapper=R/'_wf/claude-85437152/run_with_receipt.py';wrapper_sha='845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest()==wrapper_sha
command=[sys.executable,'-I','-B','-X','utf8',str(wrapper),str(F),LABEL,'--diagnostic','pytest','--leg','A','--label',LABEL,'--',*scope]
(O/'START.json').write_text(json.dumps({'head':HEAD,'command':command,'before':before,'cases':cases,'pg_reused':'ROOT_HEALTH268_PG.RESULT.json3a69b1dd','status':'START_AUTHORIZED_NOT_RESULT'},indent=2)+'\n',encoding='utf-8')
print('START '+LABEL,flush=True)
with (O/'wrapper.stdout.log').open('x',encoding='utf-8') as out,(O/'wrapper.stderr.log').open('x',encoding='utf-8') as err:
    done=subprocess.run(command,cwd=R,stdout=out,stderr=err)
after=identity();assert after==before
assert hashlib.sha256(wrapper.read_bytes()).hexdigest()==wrapper_sha
run=F/'.cache/linux-gate'/LABEL
shutil.copytree(run,O/'run-archive')
receipt_path=R/'.cache/integration/receipts'/f'{LABEL}.json'
shutil.copyfile(receipt_path,O/'canonical-receipt.json')
receipt=json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
summaries=list(run.glob('run-*/summary.json'));assert len(summaries)==1
summary=json.loads(summaries[0].read_text(encoding='utf-8'))
(O/'PHYSICAL_PROOF.json').write_text(json.dumps({'before':before,'after':after,'raw_exact':True,'wrapper_sha256':wrapper_sha},indent=2)+'\n',encoding='utf-8')
record={'format':'root.si8.health18.actual-diagnostic.v1','head':HEAD,'tree':packet['tree'],'exit':done.returncode,'cases':18,'selectors':scope,'actual':summary,'receipt':receipt,'identity':'FULL_RAW_BLOB_SHA1_AND_SHA256_BEFORE_AFTER_EXACT','qualification':'DIAGNOSTIC_NOT_QUALIFYING; no98replay/no54paths wholeacceptance','source_or_HF_changed':False}
result=C/'ROOT_HEALTH18_ACTUAL_RESULT.json'
with result.open('x',encoding='utf-8') as f:f.write(json.dumps(record,indent=2,sort_keys=True)+'\n')
print('TERMINAL',done.returncode,hashlib.sha256(result.read_bytes()).hexdigest(),flush=True)
raise SystemExit(done.returncode)
