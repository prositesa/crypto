from pathlib import Path
import json,runpy,subprocess,sys
m=runpy.run_path('/input/scripts/lock.py',run_name='_readonly_original_lock_diagnostic')
held=m['_versions_of_lock'](Path('/input/requirements-dev.lock'))
held={n:v for n,v in held.items() if n not in m['WINDOWS_ONLY_NAMES']}
held['anyio']='4.16.0'
assert held['ruff']=='0.16.10'
base,extras=m['read_groups'](Path('/input/pyproject.toml'))
process_groups={g:rs for g,rs in extras.items() if g != m['DEV_GROUP']}
requirements=sorted(set([*base,*(r for rs in process_groups.values() for r in rs),*extras[m['DEV_GROUP']]]))
assert len(requirements)==19 and 'ruff==0.16.10' in requirements
req=Path('/output/requirements.in');req.write_text(''.join(r+'\n' for r in requirements),encoding='utf-8')
cons=Path('/output/constraints.txt');cons.write_text(''.join(f'{n}=={v}\n' for n,v in sorted(held.items())),encoding='utf-8')
cmd=m['resolve_command'](Path(sys.executable),req,Path('/output/pip-report.json'),constraints_file=cons,uploaded_prior_to='2026-11-09T00:00:00Z')
assert cmd.count('--quiet')==1
cmd.remove('--quiet')
Path('/output/ARGV.json').write_text(json.dumps(cmd,indent=2)+'\n',encoding='utf-8')
with Path('/output/pip.stdout.log').open('wb') as stdout,Path('/output/pip.stderr.log').open('wb') as stderr:
 done=subprocess.run(cmd,stdout=stdout,stderr=stderr,check=False,timeout=180)
print(json.dumps({'scope':'ONE_FAILED_DEV_DIAGNOSTIC_ONLY_NOT_FULL_RESOLUTION','pip_exit':done.returncode,'original_command_except_quiet':True}),flush=True)
raise SystemExit(done.returncode)
