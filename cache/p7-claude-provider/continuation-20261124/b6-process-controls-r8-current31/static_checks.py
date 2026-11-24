import ast,hashlib,json,os,subprocess
from pathlib import Path
r=Path(r'C:/Users/NSDAA/CRYPTO');h=r/'.cache/p7-claude-provider/continuation-20261124/b6-process-controls-r8-current31';env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
names=sorted(p.relative_to(h/'source').as_posix() for p in (h/'source').rglob('*.py'));checks=[];sources={}
# Development-only guard: a failed edit must not replay identical static inputs.
configuration_hash = hashlib.sha256((r/'pyproject.toml').read_bytes()).hexdigest()
input_hashes = {name:hashlib.sha256((h/'source'/name).read_bytes()).hexdigest() for name in names}
previous = json.loads((h/'STATIC.json').read_text()) if (h/'STATIC.json').exists() else {}
if previous.get('configuration_sha256') == configuration_hash and input_hashes == {name:row['sha256'] for name,row in previous.get('source',{}).items()}:
 print('REUSE UNCHANGED '+str(previous['verdict']))
 raise SystemExit(0)

for name in names:
 p=h/'source'/name
 q=subprocess.run([str(r/'.venv/Scripts/ruff.exe'),'format','--config',str(r/'pyproject.toml'),'--stdin-filename',name,'--no-cache','-'],cwd=r,input=p.read_bytes(),capture_output=True,env=env);assert q.returncode==0;p.write_bytes(q.stdout);raw=p.read_bytes();ast.parse(raw);out=h/'shadow'/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw);sources[name]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'AST':'PARSED'}
 for label,args in [('ruff',['check','--output-format','json']),('format',['format','--check'])]:
  cmd=[str(r/'.venv/Scripts/ruff.exe'),*args,'--config',str(r/'pyproject.toml'),'--stdin-filename',name,'--no-cache','-'];q=subprocess.run(cmd,cwd=r,input=raw,capture_output=True,env=env);checks.append({'tool':label,'path':name,'exit':q.returncode,'stdout':q.stdout.decode(),'stderr':q.stderr.decode()})
# All original29 union source paths, normal actual5f imports; no product Python imports.
original=['tests/unit/scaffold/test_linux_gate_precondition.py','tests/unit/scaffold/test_linux_gate_router.py','deploy/router/brain_spawn_helper.py','scripts/linux_cli_install_control.py','scripts/linux_gate.py','scripts/linux_si9_root_control.py','src/trader_harness/supervisor/account_control.py','src/trader_harness/supervisor/attest_output.py','src/trader_harness/supervisor/runner.py','src/trader_safebox/attestd/execution.py','src/trader_safebox/attestd/helper_client.py','src/trader_safebox/attestd/reply.py','tests/unit/brain/fakecli/__init__.py','tests/unit/brain/fakecli/fake_cli.py','tests/unit/brain/fakecli/fake_signin.py','tests/unit/brain/test_account_status_nonzero.py','tests/unit/brain/test_fakecli.py','tests/unit/deploy/brain_call_scenarios.py','tests/unit/deploy/brain_credential_audit.py','tests/unit/deploy/brain_security_controls.py','tests/unit/deploy/brain_signin_controls.py','tests/unit/deploy/brain_special_process.py','tests/unit/deploy/brain_special_status.py','tests/unit/deploy/test_brain_clock_daemon_relay.py','tests/unit/deploy/test_brain_exec_failure_marker.py','tests/unit/deploy/test_brain_security_controls.py','tests/unit/deploy/test_brain_spawn_helper.py','tests/unit/deploy/test_brain_status_cancel_native.py','tests/unit/scaffold/test_linux_cli_install_control.py','tests/unit/scaffold/test_linux_gate_brain_composed.py']
cmd=[str(r/'.venv/Scripts/mypy.exe'),'--config-file','pyproject.toml','--cache-dir',str(h/'mypy-cache'),*sorted(set(original)|set(names))];q=subprocess.run(cmd,cwd=h/'shadow',capture_output=True,env=env);checks.append({'tool':'normal-project-strict-mypy','command':cmd,'cwd':str(h/'shadow'),'exit':q.returncode,'stdout':q.stdout.decode(),'stderr':q.stderr.decode()})
report={'format':'p7.b6.r8.static.v1','base':'24aff872867c54de2dac716a019acb1b28ce0272','source':sources,'configuration_sha256':configuration_hash,'checks':checks,'verdict':'GREEN' if all(c['exit']==0 for c in checks) else 'RED','product_imports_or_tests_or_runtime_executed':False}
if report['verdict']=='RED' and not (h/'STATIC-FIRST-RED.json').exists():(h/'STATIC-FIRST-RED.json').write_text(json.dumps(report,indent=2)+'\n')
(h/'STATIC.json').write_text(json.dumps(report,indent=2)+'\n')
for c in checks:
 if c['exit']:
  if c['tool']=='ruff':
   for issue in json.loads(c['stdout']):print(c['path'],issue['location']['row'],issue['code'],issue['message'])
  else:print(c['tool'],c['stdout'])
print(report['verdict'])
