"""Prepare diagnostics without changing the candidate, HOME or worker ownership checks."""
from pathlib import Path
root=Path(__file__).resolve().parent
driver=(root/'offline_v4_real_job_cli.py').read_text()
driver=driver.replace('frozen-v4-pins.json','frozen-v4d-pins.json')
driver=driver.replace('candidates-v4/install_verified_dsh.py','candidates-v4d/install_verified_dsh.py')
driver=driver.replace("assert launch['status']=='JOB_STARTED'", "print(json.dumps({'event':'launch','result':launch}),flush=True)\nassert launch['status']=='JOB_STARTED'")
anchor='observations=[]\n'
assert driver.count(anchor)==1
diagnostic='''def diagnostic():
    result={'event':'diagnostic','job_files':{},'cgroup':{}}
    job=setup/'dsh-install-job-v1'
    if job.is_dir():
        result['job_names']=sorted(p.name for p in job.iterdir())
        for name in ('job.json','worker.json','result.json'):
            p=job/name
            if p.is_file() and not p.is_symlink() and p.stat().st_size<=65536:
                try: result['job_files'][name]=json.loads(p.read_text())
                except (ValueError,OSError) as error:result['job_files'][name]=type(error).__name__
        worker=result['job_files'].get('worker.json',{})
        pid=worker.get('identity',{}).get('pid') if isinstance(worker,dict) else None
        if type(pid) is int and pid>0:
            base=pathlib.Path('/proc')/str(pid)
            result['worker_pid']=pid;result['worker_proc_exists']=base.exists()
            if base.exists():
                try:
                    result['worker_stat']=(base/'stat').read_text()[:8192]
                    result['worker_status']=[line for line in (base/'status').read_text().splitlines() if line.startswith(('State:','Pid:','PPid:','Uid:','Gid:'))]
                    result['worker_exe_for_diagnosis_only']=os.readlink(base/'exe')
                except OSError as error:result['worker_proc_error']=type(error).__name__
    for name in ('memory.events','memory.current','memory.peak','memory.max'):
        p=pathlib.Path('/sys/fs/cgroup')/name
        if p.is_file():result['cgroup'][name]=p.read_text()[:2000]
    print(json.dumps(result,sort_keys=True),flush=True)

observations=[]
'''
driver=driver.replace(anchor,diagnostic)
driver=driver.replace("observation=call('--staged-install-status')", "observation=call('--staged-install-status')\n    print(json.dumps({'event':'status','result':observation,'seconds':round(time.monotonic()-started,3)},sort_keys=True),flush=True)\n    if observation.get('status')=='JOB_UNKNOWN' and len(observations)%5==0:diagnostic()")
driver=driver.replace("raise AssertionError('Bounded local job fixture did not reach a terminal result')", "diagnostic()\n    raise AssertionError('Bounded local job fixture did not reach a terminal result')")
target=root/'offline_v4d_real_job_cli.py'
assert not target.exists();target.write_text(driver)
linux=(root/'run_linux_installer_v4_tests.py').read_text().replace('v4','v4d')
target=root/'run_linux_installer_v4d_tests.py'
assert not target.exists();target.write_text(linux)
print('Prepared v4d names and bounded own-job diagnostics; source/home/identity/budgets untouched.')
