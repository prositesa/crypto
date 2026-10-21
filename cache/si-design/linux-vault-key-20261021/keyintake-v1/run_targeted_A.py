"""Current strengthened intake controls in strict-ASCII A; no mutant rerun."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import uuid

here=Path(__file__).resolve().parent
folder=here/'targeted-A-run0001';folder.mkdir()
source=folder/'source';shutil.copytree(here/'source',source)
pins={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
      for p in source.rglob('*') if p.is_file()}
(folder/'pins.json').write_text(json.dumps(pins,indent=2)+'\n')
plan=json.loads((here/'mutation-run0001/plan.json').read_text())
plan['mutants']=[]
(folder/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
inner=(here/'run_mutations_inner.py').read_text()
before="sys.executable,'-I','-B','-X','utf8=1'"
assert inner.count(before)==1
inner=inner.replace(before,"sys.executable,'-I','-B','-X','utf8=0'")
inner=inner.replace("root=pathlib.Path(sys.argv[1]);sys.path[:0]=[str(root/'src'),str(root)]",
 "assert sys.flags.utf8_mode==0\nroot=pathlib.Path(sys.argv[1]);sys.path[:0]=[str(root/'src'),str(root)]")
(folder/'run_inner.py').write_text(inner)
shutil.copyfile(here/'pytest.ini',folder/'pytest.ini')
image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
argv=['docker','run','--rm','--pull=never','--name','si3-intake-A-'+uuid.uuid4().hex[:12],
 '--label','codex.task=si3-intake-targeted-A-01a16039','--platform','linux/amd64',
 '--network','none','--read-only','--memory','512m','--user','1000:1000',
 '--cap-drop','ALL','--security-opt','no-new-privileges',
 '--tmpfs','/tmp:rw,exec,mode=1777,size=268435456','--env','LC_ALL=C',
 '--mount','type=bind,source='+str(source)+',target=/prototype,readonly',
 '--mount','type=bind,source='+str(folder)+',target=/control,readonly',
 '--entrypoint','/opt/venv/bin/python',image,'-I','-B','-X','utf8=0','/control/run_inner.py']
done=subprocess.run(argv,capture_output=True,timeout=60,check=False)
(folder/'stdout.txt').write_bytes(done.stdout);(folder/'stderr.txt').write_bytes(done.stderr)
receipt={'command':argv,'exit':done.returncode,'image':image,'source_pins':pins,
 'network':'none','raw_hash_semantics':'literal bytes','leg':'A','utf8_mode_asserted':0,
 'stdout_sha256':hashlib.sha256(done.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(done.stderr).hexdigest()}
for line in done.stdout.decode('ascii',errors='backslashreplace').splitlines():
    if line.startswith('INTAKE_MUTATION_RESULT '):receipt['proof']=json.loads(line.split(' ',1)[1])
(folder/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
assert done.returncode==0 and receipt['proof']['rows'][0]['cases']==9
print('A_TARGETED9_GREEN',hashlib.sha256((folder/'receipt.json').read_bytes()).hexdigest())
