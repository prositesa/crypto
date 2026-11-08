from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=Path(sys.argv[1]).resolve();Q=Path(sys.argv[2]).resolve();expected=sys.argv[3];label=sys.argv[4];Q.mkdir(parents=True,exist_ok=True);tool=R/'_wf/claude-85437152/pregate.py'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
def identity():
    index=git('ls-files','-s');return {'utc':datetime.datetime.now(datetime.UTC).isoformat(),'head':git('rev-parse','HEAD').decode().strip(),'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'status':git('status','--porcelain').decode('utf-8').splitlines(),'tracked_count':len(index.splitlines()),'index_sha256':hashlib.sha256(index).hexdigest(),'merge_base':git('merge-base','HEAD','origin/main').decode().strip(),'tool_sha256':hashlib.sha256(tool.read_bytes()).hexdigest(),'plans':{f:hashlib.sha256((R/f).read_bytes()).hexdigest() for f in ['.cache/p5-design/PLAN.md','.cache/brain-design/PLAN.md']}}
out=Q/(label+'_RECEIPT.json');assert not out.exists();before=identity();assert before['head']==expected and not before['status'];env=dict(os.environ);env['MYPYPATH']=str(W/'src')
command=[sys.executable,'-I','-B','-X','utf8',str(tool),str(W)];run=subprocess.run(command,cwd=W,env=env,capture_output=True,encoding='utf-8',errors='replace');output=run.stdout+run.stderr;log=Q/(label+'.log');log.write_text(output,encoding='utf-8');after=identity();same=all(before[k]==after[k] for k in before if k!='utc');printed=next((line.strip() for line in output.splitlines() if 'run_with_receipt.py' in line),None)
receipt={'before':before,'after':after,'exit':run.returncode,'identity':'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' if same else 'UNQUALIFIED_IDENTITY_OR_INPUTS','command':command,'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'printed_affected_command':printed,'grade':'STATIC_ONLY_NATIVE_AFTER_UNRUN'};out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print('\n'.join(line for line in output.splitlines() if 'run_with_receipt.py' not in line)[-6000:]);print(json.dumps({'head':expected,'exit':run.returncode,'identity':receipt['identity'],'receipt':str(out),'native':0}));raise SystemExit(run.returncode if same else 2)
