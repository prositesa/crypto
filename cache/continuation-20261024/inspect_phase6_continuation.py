from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/kimi-p6-chatgpt'
paths=['src/trader/config/keys.py','src/trader_domain/brain_cli.py','src/trader_domain/brain_specs.py','tests/unit/brain/test_specs.py','tests/unit/brain/test_cli_parsers_grok.py','tests/unit/brain/test_specs_grok.py']
records={}
for name in paths:
 p=tree/name
 records[name]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'modified_utc':datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat(),'bytes':p.stat().st_size}
script="Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(kimi|python|pythonw|uv|uvx)(\\.exe)?$' -and ($_.Name -match '^kimi' -or $_.CommandLine -match 'kimi_cli|kimi-p6|kimi/p6') } | ForEach-Object { [pscustomobject]@{ ProcessId=$_.ProcessId; ParentProcessId=$_.ParentProcessId; Name=$_.Name; CreationDate=$_.CreationDate; ProjectPathInArguments=($_.CommandLine -like '*NSDAA*CRYPTO*'); GrokContinuationInArguments=($_.CommandLine -like '*kimi-p6*') } } | ConvertTo-Json -Compress"
p=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],capture_output=True,text=True,encoding='utf-8',errors='replace')
print(json.dumps({'read_only':True,'source_files':records,'candidate_process_metadata_exit':p.returncode,'candidate_process_metadata':p.stdout.strip(),'process_error':p.stderr[-400:],'no_raw_process_arguments_or_credentials_output':True}),flush=True)
