"""Expose the independent review's constructor finding on exact preserved old bytes."""

import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here=Path(__file__).resolve().parent
folder=here/'constructor-regression-run0001'
folder.mkdir()
source=folder/'source'
shutil.copytree(here/'source',source)
relative='src/trader_safebox/vault/vaultkey.py'
old=here/'runs/run0003/source'/relative
old_sha=hashlib.sha256(old.read_bytes()).hexdigest()
assert old_sha=='414aa3998c69a13f243164cf560dcb89278b033830f10d931a1351e0f51c2549'
(source/relative).write_bytes(old.read_bytes())
pins={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
      for p in source.rglob('*') if p.is_file()}
(folder/'pins.json').write_text(json.dumps(pins,indent=2)+'\n')
shutil.copyfile(here/'run_inner.py',folder/'run_inner.py')
shutil.copyfile(here/'pytest.ini',folder/'pytest.ini')
previous_test=here/'runs/run0003/source/tests/safebox/vault/test_vault_key.py'
latest_test=here/'source/tests/safebox/vault/test_vault_key.py'
previous_ast=ast.parse(previous_test.read_bytes())
latest_ast=ast.parse(latest_test.read_bytes())
assert len(latest_ast.body)>len(previous_ast.body)
prefix=ast.Module(body=latest_ast.body[:len(previous_ast.body)],type_ignores=[])
assert ast.dump(previous_ast,include_attributes=False)==ast.dump(prefix,include_attributes=False)
image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
name='si3-key-old-regression-'+uuid.uuid4().hex[:12]
argv=['docker','run','--rm','--pull=never','--name',name,
      '--label','codex.task=si3-key-old-regression-01a16039',
      '--platform','linux/amd64','--network','none','--read-only','--memory','512m',
      '--user','1000:1000','--cap-drop','ALL','--security-opt','no-new-privileges',
      '--tmpfs','/tmp:rw,exec,mode=1777,size=268435456',
      '--mount','type=bind,source='+str(source)+',target=/prototype,readonly',
      '--mount','type=bind,source='+str(folder)+',target=/control,readonly',
      '--workdir','/prototype','--entrypoint','/opt/venv/bin/python',image,
      '-I','-B','-X','utf8=1','/control/run_inner.py','regression','B',
      'tests/safebox/vault/test_vault_key.py::test_constructor_refuses_64_buffer_bytes_when_a_subclass_reports_32']
started=time.monotonic()
done=subprocess.run(argv,capture_output=True,text=True,encoding='utf-8',
                    errors='backslashreplace',timeout=60,check=False)
(folder/'stdout.txt').write_text(done.stdout,encoding='utf-8')
(folder/'stderr.txt').write_text(done.stderr,encoding='utf-8')
receipt={'command':argv,'exit':done.returncode,'seconds':round(time.monotonic()-started,3),
         'source_pins':pins,'preserved_old_source_sha256':old_sha,
         'new_tests_preserve_all_previous_test_AST':True,'old_cases':379,'new_cases':6,
         'image':image,'network':'none','account_mounts':False}
for line in done.stdout.splitlines():
    if line.startswith('SI3-KEY-PROTOTYPE-RESULT '):
        receipt['proof']=json.loads(line.split(' ',1)[1])
(folder/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
proof=receipt['proof']
assert done.returncode==1 and proof['cases']==proof['failures']==2
assert proof['errors']==proof['skips']==0
print(json.dumps({'actual_exit':done.returncode,'actual_failures':proof['failures'],
                  'expected_old_bug_reproduced':True,'receipt':str(folder/'receipt.json')}))
