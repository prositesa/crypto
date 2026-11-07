from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/integration/train7-root-shell-prefix-20261107'
TOOL=R/'_wf/claude-85437152/pregate.py'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
    out=lambda *a:subprocess.check_output(['git',*a],cwd=W,encoding='utf-8').strip()
    return {'utc':datetime.datetime.now(datetime.UTC).isoformat(),'head':out('rev-parse','HEAD'),'tree':out('rev-parse','HEAD^{tree}'),'status':out('status','--porcelain').splitlines(),'index_sha256':hashlib.sha256(subprocess.check_output(['git','ls-files','-s','-z'],cwd=W)).hexdigest(),'tool_sha256':sha(TOOL),'origin_main':out('rev-parse','origin/main'),'effective_base':out('merge-base','origin/main','HEAD')}
before=identity();assert not before['status'] and before['head']=='b816e7822afe5e25ff0113178ca92c379f742cd6'
args=['C:/Python314/python.exe','-I','-B','-X','utf8',str(TOOL),str(W)]
with (Q/'DEFAULT_CURRENT_PREGATE.log').open('w',encoding='utf-8') as log:
    run=subprocess.run(args,cwd=R,stdout=log,stderr=subprocess.STDOUT,check=False)
after=identity()
receipt={'kind':'DEFAULT_STATIC_CURRENT_MAIN_PREGATE_NOT_NATIVE','before':before,'after':after,'command':args,'exit':run.returncode,'log_sha256':sha(Q/'DEFAULT_CURRENT_PREGATE.log'),'identity':'CLEAN_UNCHANGED' if all(before[x]==after[x] for x in ['head','tree','status','index_sha256','tool_sha256','effective_base']) else 'UNQUALIFIED_SOURCE_OR_INPUT_CHANGED','native':0,'source_after_native':'UNRUN','scope':'Root own PR142 original measured shell prefix fixture source only, whole/phase acceptance remainsOPEN'}
(Q/'DEFAULT_CURRENT_PREGATE_RECEIPT.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
print((Q/'DEFAULT_CURRENT_PREGATE.log').read_text(encoding='utf-8')[-6500:])
raise SystemExit(run.returncode if receipt['identity']=='CLEAN_UNCHANGED' else 2)
