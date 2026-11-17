"""Public scratch only; code objects may be parsed/compared but never executed."""
from pathlib import Path
from unittest.mock import patch
import hashlib
import importlib.machinery
import importlib.util
import json
import marshal
import os
import struct
import sys
import tempfile

D = Path(__file__).parent
raw = (D / 'PROPOSED_DELEGATED_INPUTS_v2.py').read_bytes()
spec = importlib.util.spec_from_file_location('public_stale_proposal', D / 'PROPOSED_DELEGATED_INPUTS_v2.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
checks = []


def passed(name):
    checks.append({'control': name, 'pass': True})


def reject(name, callback):
    try:
        callback()
    except (RuntimeError, FileNotFoundError):
        passed(name)
    else:
        raise AssertionError('did not reject '+name)


scratch = '\\\\?\\' + str(D.resolve()) if os.name == 'nt' else str(D.resolve())
with tempfile.TemporaryDirectory(dir=scratch) as temp:
    root = Path(temp); assert root.parent == Path(scratch)
    source = root / 'public.py'; body = b"raise RuntimeError('do not execute this public sentinel')\n"
    source.write_bytes(body)
    cache = root / '__pycache__' / ('public.' + sys.implementation.cache_tag + '.pyc'); cache.parent.mkdir()
    sources = {source: hashlib.sha256(body).hexdigest()}
    stamp = int(source.stat().st_mtime) & 0xffffffff
    valid_header = importlib.util.MAGIC_NUMBER + struct.pack('<III', 0, stamp, len(body))
    corrupt_payload = b'NOT A MARSHALLED CODE OBJECT'
    original_open = Path.open
    reads = []
    class HeaderOnly:
        def __init__(self, stream): self.stream = stream
        def __enter__(self): return self
        def __exit__(self, *args): return self.stream.__exit__(*args)
        def read(self, n=-1):
            reads.append(n); assert n == 16, 'inactive bytecode payload read'
            return self.stream.read(n)
    def guarded_open(path, *args, **kwargs):
        stream = original_open(path, *args, **kwargs)
        return HeaderOnly(stream) if path == cache else stream
    for name, header in [('stale_timestamp', importlib.util.MAGIC_NUMBER + struct.pack('<III', 0, (stamp-1)&0xffffffff, len(body))),
                         ('stale_size', importlib.util.MAGIC_NUMBER + struct.pack('<III', 0, stamp, len(body)+1))]:
        cache.write_bytes(header+corrupt_payload)
        reads.clear()
        with patch.object(Path, 'open', guarded_open):
            result = m.qualify_editable_pyc(cache, root, sources, m.CPYTHON_SOURCE_LOADER_SHA256)
        assert result['status'] == 'STALE_INACTIVE' and result['bytecode_payload_read'] is False and reads == [16]
        passed(name+'_header_only_classification')
        # CPython's own pinned SourceLoader compiles current source without
        # attempting to unmarshal the corrupt stale body. The returned code is
        # compared only; no product/sentinel code is ever executed.
        code = importlib.machinery.SourceFileLoader('public', str(source)).get_code('public')
        assert code == compile(body, str(source), 'exec')
        passed(name+'_cpython_rejects_before_unmarshal')
    malicious = marshal.dumps(compile(b'malicious = True\n', str(source), 'exec'))
    cache.write_bytes(valid_header+malicious)
    reject('valid_timestamp_header_malicious_code_still_refused', lambda: m.qualify_editable_pyc(cache, root, sources, m.CPYTHON_SOURCE_LOADER_SHA256))
    valid_payload = marshal.dumps(compile(body, str(source), 'exec'))
    cache.write_bytes(valid_header+valid_payload)
    assert m.qualify_editable_pyc(cache, root, sources, m.CPYTHON_SOURCE_LOADER_SHA256).get('status') != 'STALE_INACTIVE'
    passed('valid_timestamp_header_keeps_strict_authentication')
    for flags in (1, 3):
        cache.write_bytes(importlib.util.MAGIC_NUMBER+struct.pack('<I',flags)+b'WRONG123'+valid_payload)
        reject('hash_mode_'+str(flags)+'_never_uses_stale_exception', lambda: m.qualify_editable_pyc(cache, root, sources, m.CPYTHON_SOURCE_LOADER_SHA256))
    legacy = root/'public.pyc'; legacy.write_bytes(importlib.util.MAGIC_NUMBER+struct.pack('<III',0,(stamp-1)&0xffffffff,len(body))+valid_payload)
    reject('legacy_cache_timestamp_mismatch_remains_strict', lambda: m.qualify_editable_pyc(legacy, root, sources, m.CPYTHON_SOURCE_LOADER_SHA256))
    reject('unqualified_loader_pin_refused', lambda: m.qualify_editable_pyc(cache, root, sources, '0'*64))
    reject('missing_authenticated_source_refused', lambda: m.qualify_editable_pyc(cache, root, {}, m.CPYTHON_SOURCE_LOADER_SHA256))
assert (D/'PROPOSED_DELEGATED_INPUTS_v2.py').read_bytes() == raw
result={'status':'PASS_PUBLIC_INERT_ONLY','helper_sha256':hashlib.sha256(raw).hexdigest(),'checks':checks,'count':len(checks),
        'actual_project_body_read':False,'actual_package_import':False,'product_execution':False,'code_objects_compared_not_executed':True}
(D/'INERT_STALE_RESULT_v2.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'count':len(checks),'helper_sha256':result['helper_sha256']}))
