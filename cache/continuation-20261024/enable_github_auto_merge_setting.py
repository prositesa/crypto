import json
import subprocess
gh='C:/Program Files/GitHub CLI/gh.exe'
result=subprocess.run([gh,'api','--method','PATCH','repos/prositesa/crypto','-F','allow_auto_merge=true','--jq','{allow_auto_merge}'],capture_output=True,text=True,encoding='utf-8')
print(json.dumps({'exit':result.returncode,'output':result.stdout,'error':result.stderr}),flush=True)
raise SystemExit(result.returncode)
