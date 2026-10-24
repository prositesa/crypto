from pathlib import Path
import hashlib
import json
import os
import subprocess

tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
for args in [('rev-parse','--show-toplevel'),('rev-parse','--is-bare-repository'),('rev-parse','HEAD'),('status','--porcelain'),('diff','--name-status')]:
    done=subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=tree,capture_output=True,text=True,encoding='utf-8')
    print(json.dumps({'args':args,'exit':done.returncode,'out':done.stdout[:5000],'err':done.stderr[:1000]}),flush=True)
for n in ('GIT_DIR','GIT_WORK_TREE'):
    print(n,os.environ.get(n),flush=True)
name='tests/fixtures/vault/linux_vault_v1.json'
done=subprocess.run(['git','-c','core.fsmonitor=false','show','HEAD:'+name],cwd=tree,capture_output=True)
data=(tree/name).read_bytes()
print(json.dumps({'KAT_git_exit':done.returncode,'work_sha256':hashlib.sha256(data).hexdigest(),'Git_sha256':hashlib.sha256(done.stdout).hexdigest(),'exact':data==done.stdout,'JSON_equal':json.loads(data)==json.loads(done.stdout) if done.returncode==0 else None}),flush=True)
