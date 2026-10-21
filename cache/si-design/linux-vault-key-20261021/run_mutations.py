"""Cache-only exact-source mutation evidence, with no real key/account/network."""

import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
source = here / 'source'
folder = here / 'mutation-run0001'
folder.mkdir()
shutil.copytree(source, folder / 'source')
pins = {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(source.rglob('*')) if p.is_file()}
(folder / 'pins.json').write_text(json.dumps(pins, indent=2) + '\n')
shutil.copyfile(here / 'run_mutations_inner.py', folder / 'run_mutations_inner.py')
shutil.copyfile(here / 'pytest.ini', folder / 'pytest.ini')
mutations = [
 {'id':'M01-checksum',
  'before':'if not hmac.compare_digest(_check(decoded), check):',
  'after':'if False:', 'test':'test_a_single_character_change_anywhere_is_refused[20]'},
 {'id':'M02-canonical-key',
  'before':'if len(decoded) != KEY_BYTES or not hmac.compare_digest(_encode(decoded), encoded):',
  'after':'if len(decoded) != KEY_BYTES:',
  'test':'test_noncanonical_key_padding_bits_do_not_name_the_same_key[9]'},
 {'id':'M03-byte-length',
  'before':'byte_length = value.nbytes if isinstance(value, memoryview) else len(value)',
  'after':'byte_length = len(value)',
  'test':'test_memoryview_length_counts_bytes_instead_of_elements'},
 {'id':'M04-wipe', 'before':'buffer[:] = bytes(len(buffer))',
  'after':'buffer[:] = buffer',
  'test':'test_wipe_overwrites_the_original_buffer_and_refuses_all_later_reads'},
 {'id':'M05-copy',
  'before':'def __copy__(self) -> NoReturn:\n        raise TypeError(_NOT_COPYABLE)',
  'after':'def __copy__(self) -> NoReturn:\n        return self',
  'test':'test_shallow_and_deep_copy_are_refused'},
 {'id':'M06-redaction',
  'before':'def __repr__(self) -> str:\n        return _REDACTED',
  'after':'def __repr__(self) -> str:\n        return self.render_text()',
  'test':'test_every_printable_form_is_redacted_and_has_no_instance_dictionary'},
 {'id':'M07-traceback-input',
  'before':'decoded, problem = _decode(text)\n        del text',
  'after':'decoded, problem = _decode(text)',
  'test':'test_malformed_parser_owned_traceback_locals_do_not_retain_the_input'},
 {'id':'M08-csprng', 'before':'return cls(secrets.token_bytes(KEY_BYTES))',
  'after':'return cls(bytes(KEY_BYTES))',
  'test':'test_generate_uses_the_documented_csprng_exact_byte_count'},
 {'id':'M09-pickle',
  'before':'def __reduce_ex__(self, protocol: object) -> NoReturn:\n        del protocol\n        raise TypeError(_NOT_COPYABLE)',
  'after':'def __reduce_ex__(self, protocol: object) -> NoReturn:\n        del protocol\n        return (bytes, (bytes(KEY_BYTES),))',
  'test':'test_all_pickle_protocols_refuse_keys[4]'},
 {'id':'M10-readonly', 'before':'window = memoryview(self._buffer).toreadonly()',
  'after':'window = memoryview(self._buffer)',
  'test':'test_wipe_overwrites_the_original_buffer_and_refuses_all_later_reads'},
]
(folder / 'mutations.json').write_text(json.dumps(mutations, indent=2) + '\n')
image = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
name = 'si3-key-mutations-' + uuid.uuid4().hex[:12]
argv = ['docker','run','--rm','--pull=never','--name',name,
        '--label','codex.task=si3-key-mutations-01a16039','--platform','linux/amd64',
        '--network','none','--read-only','--memory','512m','--user','1000:1000',
        '--cap-drop','ALL','--security-opt','no-new-privileges',
        '--tmpfs','/tmp:rw,exec,mode=1777,size=268435456',
        '--mount','type=bind,source='+str(folder/'source')+',target=/prototype,readonly',
        '--mount','type=bind,source='+str(folder)+',target=/control,readonly',
        '--entrypoint','/opt/venv/bin/python',image,
        '-I','-B','/control/run_mutations_inner.py']
started=time.monotonic()
done=subprocess.run(argv,capture_output=True,text=True,encoding='utf-8',
                    errors='backslashreplace',timeout=120,check=False)
(folder/'stdout.txt').write_text(done.stdout,encoding='utf-8')
(folder/'stderr.txt').write_text(done.stderr,encoding='utf-8')
receipt={'command':argv,'exit':done.returncode,'seconds':round(time.monotonic()-started,3),
         'image':image,'source_pins':pins,'network':'none','account_mounts':False}
for line in done.stdout.splitlines():
    if line.startswith('SI3-KEY-MUTATION-RESULT '):
        receipt['proof']=json.loads(line.split(' ',1)[1])
for relative,digest in pins.items():
    assert hashlib.sha256((source/relative).read_bytes()).hexdigest()==digest
old=(here/'runs/run0002/source/tests/safebox/vault/test_vault_key.py').read_bytes()
new=(source/'tests/safebox/vault/test_vault_key.py').read_bytes()
assert ast.dump(ast.parse(old),include_attributes=False)==ast.dump(ast.parse(new),include_attributes=False)
receipt['runtime_evidence_reuse']={'run':'runs/run0002/receipt.json','each_leg_cases':379,
  'test_ast_exact':True,'old_test_sha256':hashlib.sha256(old).hexdigest(),
  'final_test_sha256':hashlib.sha256(new).hexdigest(),
  'change':'only noqa placement for intentionally tested legacy formatting',
  'production_source_exact':pins['src/trader_safebox/vault/vaultkey.py']==json.loads((here/'runs/run0002/pins.json').read_text())['src/trader_safebox/vault/vaultkey.py']}
(folder/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({'exit':done.returncode,'seconds':receipt['seconds'],
 'mutants':len(receipt.get('proof',{}).get('results',[])),
 'receipt':str(folder/'receipt.json')}))
raise SystemExit(done.returncode)
