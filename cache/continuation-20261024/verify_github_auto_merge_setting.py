import json
import subprocess
gh='C:/Program Files/GitHub CLI/gh.exe'
args=[gh,'api','--method','PATCH','repos/prositesa/crypto','--input','-','--jq','{allow_auto_merge,private,visibility}']
result=subprocess.run(args,input=json.dumps({'allow_auto_merge':True}),capture_output=True,text=True,encoding='utf-8')
print(json.dumps({'requested':{'allow_auto_merge':True},'exit':result.returncode,'output':result.stdout,'error':result.stderr}),flush=True)
result2=subprocess.run([gh,'api','repos/prositesa/crypto','--jq','{allow_auto_merge,visibility}'],capture_output=True,text=True,encoding='utf-8')
print(json.dumps({'readback_exit':result2.returncode,'readback':result2.stdout,'error':result2.stderr}),flush=True)
