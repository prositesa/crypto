import hashlib
import json
import subprocess
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
sources=['_wf/claude-85437152/pregate.py','_wf/claude-85437152/run_with_receipt.py','.cache/p5-design/PLAN.md','.cache/brain-design/PLAN.md','docs/spec/RULES-PRECEDENCE.md','docs/spec/readme-answers.md']
def git(*args):return subprocess.check_output(['git','-C',str(WT),*args]).decode('utf-8').strip()
def identity():
    return {'head':git('rev-parse','HEAD'),'origin_main':git('rev-parse','origin/main'),'tree':git('rev-parse','HEAD^{tree}'),'status':git('status','--porcelain=v1'),'index':hashlib.sha256(subprocess.check_output(['git','-C',str(WT),'ls-files','--stage'])).hexdigest(),'inputs':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in sources}}
before=identity()
assert before['head'].startswith('b0d22078f') and not before['status'], before
(Q/'REPORTEDB0D_FREEZE.json').write_text(json.dumps(before,indent=2)+'\n',encoding='utf-8')
with (Q/'REPORTEDB0D_PG.log').open('wb') as log:
    r=subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(ROOT/'_wf/claude-85437152/pregate.py'),str(WT)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
after=identity()
report={'command':'DEFAULT pregate.py SAME156 no overrides','before':before,'after':after,'exit_code':r.returncode,'clean_unchanged':before==after,'log_sha256':hashlib.sha256((Q/'REPORTEDB0D_PG.log').read_bytes()).hexdigest()}
(Q/'REPORTEDB0D_PG_RECEIPT.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report))
print((Q/'REPORTEDB0D_PG.log').read_text(encoding='utf-8',errors='replace')[-1500:])
assert r.returncode==0 and before==after
