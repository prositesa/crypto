import json
import subprocess
gh='C:/Program Files/GitHub CLI/gh.exe'
args=[gh,'api','repos/prositesa/crypto/pulls/4','--jq','{merged,merged_at,merged_by:.merged_by.login,head:.head.sha,base:.base.sha,merge_commit_sha}']
result=subprocess.run(args,capture_output=True,text=True,encoding='utf-8')
print(json.dumps({'exit':result.returncode,'output':result.stdout,'error':result.stderr}),flush=True)
