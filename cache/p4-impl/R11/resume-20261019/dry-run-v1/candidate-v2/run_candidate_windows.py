"""Unadopted cache-only prototype diagnostic; never an authoritative Linux gate."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
engine = here/'engine.py'
test = here/'test_engine_app.py'
contract = json.loads((here/'contract-01a15df5-v2.json').read_text())
assert hashlib.sha256(engine.read_bytes()).hexdigest() == contract['engine_sha256']
assert hashlib.sha256(test.read_bytes()).hexdigest() == 'd2c58ca87d2f845ad73b542ef46755998b46425591ad20ced1c93d7b99934d33'
out = here/'prototype-0001'
assert not out.exists()
out.mkdir()
pins = json.loads((root/'.cache/p4-impl/R11/resume-20261019/mapped-economics-v1/fullgate-before.json').read_text())['pins']
def unchanged():
    assert all(hashlib.sha256((root/p).read_bytes()).hexdigest() == sha for p,sha in pins.items())
unchanged()
child = '''import importlib.util,sys
from pathlib import Path
root,here,out=map(Path,sys.argv[1:])
sys.path[:0]=[str(root/'src'),str(root)]
import trader.risk
spec=importlib.util.spec_from_file_location('trader.risk.engine',here/'engine.py')
assert spec is not None and spec.loader is not None
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
setattr(trader.risk,'engine',module)
spec.loader.exec_module(module)
import pytest
raise SystemExit(pytest.main(['-q','--tb=short','-o','cache_dir='+str(out/'pytest-cache'),'--basetemp='+str(out/'tmp'),str(here/'test_engine_app.py')]))
'''
(out/'child.py').write_text(child,encoding='utf-8')
command=[str(root/'.venv/Scripts/python.exe'),'-I',str(out/'child.py'),str(root),str(here),str(out)]
result=subprocess.run(command,cwd=root,capture_output=True,timeout=120)
(out/'stdout.txt').write_bytes(result.stdout)
(out/'stderr.txt').write_bytes(result.stderr)
unchanged()
(out/'receipt.json').write_text(json.dumps({'kind':'UNADOPTED_CACHE_ONLY_WINDOWS_PROTOTYPE',
    'command':command,'exit':result.returncode,'authoritativeLinuxGate':False,
    'all961TrackedSourceBytesUnchanged':True,'engineSha256':hashlib.sha256(engine.read_bytes()).hexdigest(),
    'testSha256':hashlib.sha256(test.read_bytes()).hexdigest()},indent=2)+'\n')
print(result.stdout.decode('utf-8',errors='replace'))
print(result.stderr.decode('utf-8',errors='replace'))
raise SystemExit(result.returncode)
