"""One read-only observation through the current official precondition census."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time

root=Path('C:/Users/NSDAA/CRYPTO')
source=root/'.claude/worktrees/p6-phase-join-01a20b61'
out=Path(__file__).resolve().parent
result=out/'OBSERVATION.json'
assert not result.exists()
sha=lambda data:hashlib.sha256(data).hexdigest()
git=lambda *args:subprocess.check_output(['git',*args],cwd=source,text=True).strip()
before_head=git('rev-parse','HEAD')
before_status=git('status','--porcelain')
assert not before_status
tool=source/'scripts/linux_gate.py'
tool_before=sha(tool.read_bytes())
spec=importlib.util.spec_from_file_location('p7_official_current_census',tool)
gate=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=gate
spec.loader.exec_module(gate)
link=gate.RouterLink.default('test2')
record={'format':'p7.test2.official-readonly-preconditions.v1','source':str(source),'source_head_before':before_head,'gate_sha256':tool_before,'program_sha256':gate.PRECONDITION_CENSUS_SHA256,'target':'test2','hostname':link.target.hostname,'host':link.target.host,'purpose':'role','test_or_install_or_deploy_started':False,'filesystem_mutation_on_target':False,'acceptance_or_phase_credit':False}
record['host_before']={'utc_ns':time.time_ns(),'monotonic_ns':time.monotonic_ns()}
try:
    gate.check_target(link,out)
    code,output=link.remote(gate.target_census_command('role',target='test2'),cwd=out)
    record['transport_exit']=code
    (out/'transport.stdout.txt').write_bytes(output.encode('utf-8'))
    raw,census=gate.target_census_answer('role',code,output)
    record['census']=census
    (out/'census.canonical.json').write_bytes(raw)
    record['canonical_census_sha256']=sha(raw)
    record['state']='RECORDED_PUBLIC_METADATA_ONLY'
except Exception as error:
    record['state']='REFUSED_OR_UNMEASURED_PRESERVED'
    record['error_class']=type(error).__name__
    record['error']=str(error)
    raise
finally:
    record['host_after']={'utc_ns':time.time_ns(),'monotonic_ns':time.monotonic_ns()}
    record['source_head_after']=git('rev-parse','HEAD')
    record['source_status_after']=git('status','--porcelain')
    record['gate_sha256_after']=sha(tool.read_bytes())
    record['tool_bytes_held']=record['gate_sha256_after']==tool_before
    with result.open('xb') as stream:
        stream.write((json.dumps(record,indent=2)+'\n').encode())
assert record['tool_bytes_held']
print(json.dumps({'path':str(result),'sha256':sha(result.read_bytes()),'state':record['state'],'words':record['census']['words'],'source_held':before_head==record['source_head_after'] and not record['source_status_after']}))
