"""Fresh intake-only controls and mutants; no credit from old key-envelope epoch."""

import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here=Path(__file__).resolve().parent
folder=here/'mutation-run0001';folder.mkdir()
source=folder/'source';shutil.copytree(here/'source',source)
pins={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
      for p in sorted(source.rglob('*')) if p.is_file()}
(folder/'pins.json').write_text(json.dumps(pins,indent=2)+'\n')
for name in ['run_mutations_inner.py','pytest.ini']:shutil.copyfile(here/name,folder/name)
mutants=[
 {'id':'I01-fifo-only','before':'if not stat.S_ISFIFO(observed.st_mode):','after':'if False:',
  'tests':['test_regular_fd_is_refused_and_closed_without_reading']},
 {'id':'I02-close','before':'os.close(fd)','after':'pass',
  'tests':['test_socket_fd_is_refused_and_closed']},
 {'id':'I03-fixed-cap','before':'MAX_KEY_INTAKE_BYTES: Final = 1024','after':'MAX_KEY_INTAKE_BYTES: Final = 1025',
  'tests':['test_cap_filling_or_overflow_payload_never_reads_more_than_one_kib[1024]']},
 {'id':'I04-payload-wipe','before':'payload[:] = bytes(len(payload))','after':'payload[:] = payload',
  'tests':['test_payload_bytearray_is_wiped_after_success_and_refusal[True]']},
 {'id':'I05-partial-key-wipe','before':'if current is not None:\n            current.wipe()',
  'after':'if current is not None:\n            pass',
  'tests':['test_a_valid_current_key_is_wiped_when_next_key_parse_fails']},
 {'id':'I06-raw-registration','before':'masker.add(bytes(value))','after':'pass',
  'tests':['test_registration_masks_raw_and_complete_tvk1_renderings']},
 {'id':'I07-full-registration','before':'masker.add(_key_text(value))','after':'pass',
  'tests':['test_registration_masks_raw_and_complete_tvk1_renderings']},
]
baseline=sorted({t for row in mutants for t in row['tests']}|{
 'test_cap_filling_or_overflow_payload_never_reads_more_than_one_kib[1025]',
 'test_cap_filling_or_overflow_payload_never_reads_more_than_one_kib[2048]',
 'test_already_closed_fd_and_negative_fd_give_key_missing'})
(folder/'plan.json').write_text(json.dumps({'baseline_tests':baseline,'mutants':mutants},indent=2)+'\n')
image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
name='si3-intake-mutations-'+uuid.uuid4().hex[:12]
argv=['docker','run','--rm','--pull=never','--name',name,
      '--label','codex.task=si3-intake-mutations-01a16039','--platform','linux/amd64',
      '--network','none','--read-only','--memory','512m','--user','1000:1000',
      '--cap-drop','ALL','--security-opt','no-new-privileges',
      '--tmpfs','/tmp:rw,exec,mode=1777,size=268435456',
      '--mount','type=bind,source='+str(source)+',target=/prototype,readonly',
      '--mount','type=bind,source='+str(folder)+',target=/control,readonly',
      '--entrypoint','/opt/venv/bin/python',image,'-I','-B','/control/run_mutations_inner.py']
started=time.monotonic()
done=subprocess.run(argv,capture_output=True,timeout=120,check=False)
(folder/'stdout.txt').write_bytes(done.stdout);(folder/'stderr.txt').write_bytes(done.stderr)
receipt={'image':image,'command':argv,'exit':done.returncode,
         'seconds':round(time.monotonic()-started,3),'source_pins':pins,
         'network':'none','account_mounts':False,'root_repo_mount':False,
         'raw_hash_semantics':'actual subprocess bytes, including per-child base64 and decoded write_bytes',
         'stdout_sha256':hashlib.sha256(done.stdout).hexdigest(),
         'stderr_sha256':hashlib.sha256(done.stderr).hexdigest()}
for line in done.stdout.decode('utf-8',errors='backslashreplace').splitlines():
    if line.startswith('INTAKE_MUTATION_RESULT '):receipt['proof']=json.loads(line.split(' ',1)[1])
for row in receipt.get('proof',{}).get('rows',[]):
    for stream in ['stdout','stderr']:
        raw=base64.b64decode(row[stream+'_b64'])
        assert hashlib.sha256(raw).hexdigest()==row[stream+'_sha256']
        (folder/(row['id']+'.'+stream+'.txt')).write_bytes(raw)
for relative,digest in pins.items():assert hashlib.sha256((here/'source'/relative).read_bytes()).hexdigest()==digest
(folder/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({'exit':done.returncode,'seconds':receipt['seconds'],
                  'rows':len(receipt.get('proof',{}).get('rows',[])),'receipt':str(folder/'receipt.json')}))
raise SystemExit(done.returncode)
