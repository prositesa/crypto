"""Correct static transport-count metadata from the actual immutable source."""
from pathlib import Path
import ast
import base64
import hashlib
import json
import shlex
import zipfile
import zlib

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
source=C/'.cache/integration/frozen/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125/scripts/linux_gate.py'
rows=[x for x in ast.parse(source.read_bytes()).body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=='ROUTER_PYTHON']
assert len(rows)==1
router_python=ast.literal_eval(rows[0].value)
assert router_python=='/usr/local/bin/python3.14'
old=(A/'MANIFEST.json').read_bytes()
assert sha(A/'MANIFEST.json')=='e3ee5dd732d78d6f09b3da72284bd3691bd1c9af559ada4fac9aa155357a8876'
(A/'MANIFEST.initial-transport.json').write_bytes(old)
(A/'PACKET_ARCHIVE.initial-transport.json').write_bytes((A/'PACKET_ARCHIVE.json').read_bytes())
m=json.loads(old)
program=(A/'NATIVE_PROGRAM.py.txt').read_bytes()
encoded=base64.b64encode(zlib.compress(program,9)).decode('ascii')
wrapper='import base64,zlib;exec(zlib.decompress(base64.b64decode('+repr(encoded)+')))'
command=shlex.join(('exec',router_python,'-I','-S','-B','-c',wrapper))
m['original_transport_chars']=len(command)
m['original_ROUTER_PYTHON']=router_python
m['transport_metadata_correction']='Initial sealed packet838d preserved; only prior count assumed /opt/venv. Actual host always uses original Gate constant; source/native program/static pins unchanged.'
(A/'MANIFEST.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
initial=A/'P7-TEST2-ROOT6404-PUBLIC-READ.zip'
assert sha(initial)=='838d83252548f85aef9a6baa2a249721c1bb17556e1b7b93b30721d953d319cb'
final=A/'P7-TEST2-ROOT6404-PUBLIC-READ-R2.zip'
with zipfile.ZipFile(initial) as before,zipfile.ZipFile(final,'x',compression=zipfile.ZIP_DEFLATED) as after:
 for name in before.namelist():
  raw=(A/'MANIFEST.json').read_bytes() if name=='MANIFEST.json' else before.read(name)
  after.writestr(name,raw)
 for name in ('MANIFEST.initial-transport.json','PACKET_ARCHIVE.initial-transport.json'):
  after.write(A/name,name)
with zipfile.ZipFile(final) as z:
 assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==18
 for name in z.namelist():
  p=C/'.cache/integration/run-logs'/Path(name).name if name.startswith('reused-linux-archive/') else A/name
  assert z.read(name)==p.read_bytes(),name
r={'packet':str(final),'sha256':sha(final),'unique_CRC_byte_verified_members':18,'manifest_sha256':sha(A/'MANIFEST.json'),'initial_packet_preserved_sha256':sha(initial),'source_program_static_pins_unchanged':True,'no_target_read_or_effect_executed':True}
(A/'PACKET_ARCHIVE.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r))
