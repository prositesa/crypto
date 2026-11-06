from pathlib import Path
import hashlib
import json
import subprocess
import sys
from types import ModuleType

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p6-role-host-artifact-reader'
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/windows-host-artifact-capture-20261106'
path=WORK/'scripts/linux_gate.py'
data=path.read_bytes()
assert hashlib.sha256(data).hexdigest()=='1c9fec340a0be21d437890edf9f54e5afed435d2498d5c70c189034f58008d79'
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK).decode().strip()
assert head=='01370addf1f429fca363a1f84f0ae55e0e580594'
name='root_fixed_ctypes_import_diagnostic'
module=ModuleType(name)
module.__file__=str(path)
assert name not in sys.modules
sys.modules[name]=module
observed=[]
try:
    exec(compile(data,str(path),'exec'),module.__dict__)
    try:
        module._role_windows_artifact_reader()
    except module.InfraError as error:
        tb=error.__traceback__
        while tb is not None:
            frame=tb.tb_frame
            if frame.f_code.co_name=='owned_import':
                observed.append({key:frame.f_locals.get(key) for key in ('imported','fromlist','level')})
            tb=tb.tb_next
        result={'state':'FAILED_READER_ONLY_DIAGNOSTIC_NO_ARTIFACT_OR_NATIVE_EXECUTION',
                'head':head,'exception':type(error).__name__,'safe_refused_import_fields':observed,
                'original_whole_host_admission':'RED before actual artifact capture',
                'native_or_image_or_phase_accepted':False}
        assert observed
    else:
        raise AssertionError('Failure not reproduced; no inferred cause')
finally:
    del sys.modules[name]
assert path.read_bytes()==data
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK).decode().strip()==head
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK).strip()
(BASE/'HOST_ADMISSION_013_FAILURE_AND_IMPORT_DIAGNOSTIC.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
