"""Pre-copy checks for both manifest entries: exact public artifact plus focused suite."""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

root=Path(__file__).resolve().parent
expected={'install_verified_dsh.py':'b3e9398aa56b954a2d7563c6061f1c576f4f10618c75e385342dd5166b9079fa',
          'test_install_verified_dsh.py':'9cbf105ca107b86742ea9acf86c5a3debb81e4da46637b64d50bf8f205aec6f2'}
for name,sha in expected.items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==sha, 'Reviewed source/test changed'
wheel=root.parent/'dsh-account-router-20261021/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl'
assert not wheel.is_symlink() and wheel.is_file()
assert wheel.stat().st_size==96833408
digest=hashlib.sha256()
with wheel.open('rb') as stream:
    while block:=stream.read(1048576):digest.update(block)
assert digest.hexdigest()=='71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78'
result=subprocess.run([sys.executable,'-I','-S','-B',str(root/'test_install_verified_dsh.py')],cwd=root,capture_output=True,text=True)
stamp=str(time.time_ns())
(root/('precopy-'+stamp+'.stdout.txt')).write_text(result.stdout)
(root/('precopy-'+stamp+'.stderr.txt')).write_text(result.stderr)
receipt={'official_wheel_size':96833408,'official_wheel_sha256':digest.hexdigest(),
         'source_test_pins':expected,'exit':result.returncode,
         'stdout':'precopy-'+stamp+'.stdout.txt','stderr':'precopy-'+stamp+'.stderr.txt'}
(root/('precopy-'+stamp+'.json')).write_text(json.dumps(receipt,indent=2)+'\n')
print('Exact official public wheel/source/test pins verified before transfer.',flush=True)
print(result.stderr[-4500:] if result.returncode else result.stderr[-350:])
raise SystemExit(result.returncode)
