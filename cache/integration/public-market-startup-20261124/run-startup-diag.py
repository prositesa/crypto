import importlib.util
import json
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

canonical=Path('C:/Users/NSDAA/CRYPTO')
source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/public-market-startup-20261124')
label='DIAG-PUBLIC-STARTUP-6acb-B'
base=canonical/'.cache/integration/public-market-startup-20261124'
output=base/label
frozen=base/'frozen'/label
spec=importlib.util.spec_from_file_location('shared_startup_qualify',canonical/'_wf/claude-85437152/qualify.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
output.mkdir(parents=True,exist_ok=False)
before=None
record={'label':label,'source':str(source),'frozen':str(frozen),'scope':'DIAGNOSTIC_NOT_QUALIFYING','native':False}
try:
    frozen.parent.mkdir(parents=True,exist_ok=True)
    module.receipt.git(canonical,'worktree','add','--detach',str(frozen),'6acbf71b93a0ea4ddee3640f28ed46fc65d6421b')
    before=module.receipt.ident(frozen)
    code,receipt=module.receipt.run_receipted(frozen,label,
        ['pytest','--leg','B','--label',label,'--','tests/unit/scaffold/test_public_market_startup.py'],
        diagnostic=True)
    record.update(exit=code,receipt=receipt)
    proven=(receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
            and module.terminal_summary(frozen,Namespace(target='x86'),receipt))
    record['terminal_proven']=proven
    module.receipt.write_json(output/'workflow.json',record)
    archive,digest=module.archive_logs(output,frozen,label)
    record.update(archive=str(archive),archive_sha256=digest)
    if proven:
        module.cleanup(frozen,frozen.parent,source,before)
        record['frozen_removed']=True
    else:
        record['frozen_removed']=False
except BaseException as error:
    record.update(error=f'{type(error).__name__}: {error}',frozen_removed=False)
    module.receipt.write_json(output/'result.json',record)
    raise
module.receipt.write_json(output/'result.json',record)
print(json.dumps(record))
raise SystemExit(record['exit'])
