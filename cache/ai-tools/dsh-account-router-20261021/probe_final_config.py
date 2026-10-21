"""Correct one nonexistent patch row; inspect only effective config, no task."""
from __future__ import annotations
import json
import pathlib
import re
import subprocess

ROOT=pathlib.Path(__file__).resolve().parent
original=(ROOT/'offline-account-profile.yml').read_text()
assert original.count('id: session-title-first-prompt-llm\n')==1
fixed=original.replace('id: session-title-first-prompt-llm\n','id: session-title-llm\n')
patch=ROOT/'offline-account-profile-v2.yml'
patch.write_text(fixed)
argv=['docker','run','--rm','--platform','linux/arm64','--network','none','--read-only',
      '--memory','768m','--cpus','1','--pids-limit','64','--cap-drop','ALL',
      '--security-opt','no-new-privileges','--tmpfs','/tmp:rw,exec,size=536870912',
      '--workdir','/tmp','--env','DSH_HOME=/tmp/dsh','--env','DSH_TELEMETRY_DISABLED=1',
      '--mount','type=bind,source='+str(ROOT/'runtime-0.2.1rc2-arm64')+',target=/probe,readonly',
      '--mount','type=bind,source='+str(patch)+',target=/account-profile.yml,readonly',
      '--entrypoint','/probe/deepseek_harness_runtime/runtime/deepseek-harness-sdk-runtime-linux-arm64',
      'trader-linux-test-arm64:844f8d0b8a3b','--patch','/account-profile.yml','--profile','headless','--dump-config']
r=subprocess.run(argv,capture_output=True,text=True,timeout=55)
(ROOT/'account-effective-config-v2.stdout.txt').write_text(r.stdout)
(ROOT/'account-effective-config-v2.stderr.txt').write_text(r.stderr)
assert r.returncode==0 and not r.stderr.strip()
blocks={}
for match in re.finditer(r'^- id: ([^\n]+)\n(.*?)(?=^- id: |\Z)',r.stdout,re.MULTILINE|re.DOTALL):
    blocks[match[1].strip()]=match[2]
for row in ('credentials','authorization','deepseek-account'):
    assert row in blocks and '  disabled: true' not in blocks[row]
assert 'provider: deepseek-account' in blocks['agent-default-model']
assert '  disabled: true' in blocks['session-title-llm']
tools=[key for key in blocks if key.startswith('tool-')]
assert tools and all('  disabled: true' in blocks[key] for key in tools)
receipt={'exit':r.returncode,'stderr_empty':True,'scope':'static effective-row observations only; not runtime tool-schema or authenticated proof',
         'source_change':'only nonexistent session-title-first-prompt-llm row -> session-title-llm',
         'model_provider':'deepseek-account','account_auth_rows_enabled':True,
         'all_dump_tool_prefix_rows_disabled':True,'dump_tool_prefix_row_count':len(tools),
         'actual_authenticated_calls':0,'network':'none','credentials_mounted':False}
(ROOT/'account-effective-config-v2-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
