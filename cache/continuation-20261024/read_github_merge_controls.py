import json
import subprocess
gh='C:/Program Files/GitHub CLI/gh.exe'
queries=[['api','repos/prositesa/crypto/branches/main/protection'],['api','repos/prositesa/crypto/rulesets'],['api','repos/prositesa/crypto','--jq','{allow_auto_merge,allow_merge_commit,allow_squash_merge,allow_rebase_merge}']]
for args in queries:
    result=subprocess.run([gh,*args],capture_output=True,text=True,encoding='utf-8')
    print(json.dumps({'query':args[1], 'exit':result.returncode,'output':result.stdout,'error':result.stderr},ensure_ascii=True),flush=True)
