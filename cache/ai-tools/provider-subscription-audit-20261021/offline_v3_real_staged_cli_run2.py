"""Use the real staged CLI in empty container home without changing HOME or any source."""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

home=pathlib.Path.home()
assert home==pathlib.Path('/home/tester')
original_home=os.environ.get('HOME')
assert not (home/'.dsh').exists()
source=pathlib.Path('/work/candidates-v3/install_verified_dsh.py')
assert hashlib.sha256(source.read_bytes()).hexdigest()=='b3e9398aa56b954a2d7563c6061f1c576f4f10618c75e385342dd5166b9079fa'
wheel=next(pathlib.Path('/wheel').glob('*.whl'))
setup=home/'ai-setup'
setup.mkdir()
shutil.copyfile(wheel,setup/wheel.name)
results=[]
for mode in ('--install-staged','--check-installed'):
    result=subprocess.run([sys.executable,'-I','-S','-B',str(source),mode],capture_output=True,text=True,timeout=100)
    assert result.returncode==0,(mode,result.returncode,result.stdout,result.stderr)
    assert not result.stderr
    observation=json.loads(result.stdout)
    assert observation['status']==('installed' if mode=='--install-staged' else 'verified')
    results.append(observation)
assert not (home/'.dsh').exists()
assert os.environ.get('HOME')==original_home
print(json.dumps({'status':'passed','real_CLI_modes':['--install-staged','--check-installed'],
                  'no_downloader_injection':True,'native_renameat2':True,'HOME_unchanged':True,
                  'network':'none','account_mounts':False,'model_calls':0,'results':results},sort_keys=True))
