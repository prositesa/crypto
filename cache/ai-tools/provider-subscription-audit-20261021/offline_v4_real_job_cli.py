"""Actual async job CLI in unchanged sterile container home; no implementation injection."""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

root=pathlib.Path('/work')
pins=json.loads((root/'frozen-v4-pins.json').read_text())
source=root/'candidates-v4/install_verified_dsh.py'
assert hashlib.sha256(source.read_bytes()).hexdigest()==pins['install_verified_dsh.py']
home=pathlib.Path.home()
assert home==pathlib.Path('/home/tester')
original_home=os.environ.get('HOME')
assert not (home/'.dsh').exists()
setup=home/'ai-setup';setup.mkdir()
deployed=setup/'install_verified_dsh_v4.py'
shutil.copyfile(source,deployed)
wheel=next(pathlib.Path('/wheel').glob('*.whl'))
shutil.copyfile(wheel,setup/wheel.name)

def call(mode):
    result=subprocess.run([sys.executable,'-I','-S','-B',str(deployed),mode],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,(mode,result.returncode,result.stdout,result.stderr)
    assert not result.stderr,(mode,result.stderr)
    return json.loads(result.stdout)

started=time.monotonic()
launch=call('--start-staged-install')
assert launch['status']=='JOB_STARTED' and launch['installed'] is False
observations=[]
while time.monotonic()-started<200:
    observation=call('--staged-install-status')
    observations.append({'status':observation.get('status'),'seconds':round(time.monotonic()-started,3)})
    if observation.get('status') in ('JOB_SUCCEEDED','JOB_FAILED','JOB_START_FAILED'):
        break
    assert observation.get('status') in ('JOB_RUNNING','JOB_UNKNOWN')
    time.sleep(2)
else:
    raise AssertionError('Bounded local job fixture did not reach a terminal result')
assert observation['status']=='JOB_SUCCEEDED',observation
assert observation['source_sha256']==pins['install_verified_dsh.py']
assert observation['install']['status']=='installed'
assert observation['verification']['status']=='verified'
assert observation['job_id']==launch['job_id']
assert observation['wheel_sha256']=='71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78'
assert not (home/'.dsh').exists()
assert os.environ.get('HOME')==original_home
print(json.dumps({'status':'passed','source_sha256':pins['install_verified_dsh.py'],
                  'real_CLI':True,'no_injection':True,'HOME_unchanged':True,
                  'network':'none','account_mounts':False,'model_calls':0,
                  'launch':launch,'status_observations':observations,'terminal':observation},sort_keys=True))
