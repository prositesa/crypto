from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet=root/'.cache/p6-full-closure/sync-incremental-performance-20261104'
baseline=json.loads((packet/'root-baseline/WINDOWS-CAUSAL-BASELINE-v2.json').read_text(encoding='utf-8'))
assert baseline['exit']==1 and baseline['source_held'] and '4 failed' in baseline['tail']
assert subprocess.check_output(['git','status','--porcelain'],cwd=work)==b''
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()=='6506ba8c71e1eac82424794b3fe7efde23a89ab9'
subprocess.run(['git','switch','-c','codex/sync-incremental-state'],cwd=work,check=True)
ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
name='scripts/sync_state.py'
path=work/name
assert hashlib.sha256(path.read_bytes()).hexdigest()==ready['files'][name]['before_sha256']
data=(packet/'files'/name).read_bytes()
assert hashlib.sha256(data).hexdigest()==ready['files'][name]['after_sha256']
path.write_bytes(data)
path=work/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
lines=text.splitlines()
for index,line in enumerate(lines):
    if line.startswith('- **SYNC incremental causal baseline '):
        lines[index]='- **SYNC incremental native candidate CURRENT (ROOT01a187fc / win-naji):** Original6506production58d7/test2d73 actualWindowsdevelopment4FAIL proves duplicatebaseparse/redundantimports; sourceheld/no inferenceaboutDocker/ARM. FirsthostTEMPstartupfailedbeforecollection retained, explicitPython314+lockedpackages+taskTEMP onlyuncollected4run. Adoptedcandidate5562sourcefcc37/133diff+alloldtestASTheld; ONEparsedBase/sharedlockedround +exact-bytebatchedobjectdedup; alluncachedsecretreads/filters/racy/conflicts/deletion/historypreserved. NEXTsamefour+fullaffectedmodule/native/SAMEreview/currentgate/finalSIZE/PR; no actualroundspeedup/phaseclaim.'
text='\n'.join(lines)+'\n'
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',name],cwd=work,check=True)
subprocess.run(['git','commit','-m','perf(sync): reuse checkpoint and skip importing identical stored bytes'],cwd=work,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip())
