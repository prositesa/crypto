from pathlib import Path
from unittest.mock import patch
import hashlib
import importlib.util
import json
import marshal
import os
import struct
import sys
import tempfile

D = Path(__file__).parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, D/file)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


m = load('public_tail_helper', 'PROPOSED_DELEGATED_INPUTS_v2.py')
driver = load('public_tail_driver', 'TAIL_ONLY_v4.py')
checks = []


def passed(name):
    checks.append({'control': name, 'pass': True})


def data(source, body, flags=3, code=None):
    return importlib.util.MAGIC_NUMBER+struct.pack('<I',flags)+importlib.util.source_hash(body)+marshal.dumps(compile(body if code is None else code, str(source), 'exec'))


raw = (D/'TAIL_ONLY_v4.py').read_bytes()
assert b'all_distribution_input_bytes_unchanged_since_input_before3' not in raw
assert b'all_distribution_nonbytecode_static_inputs_unchanged_since_input_before3' in raw
passed('tail_contract_excludes_bytecode_immutability_assumption')
scratch = '\\\\?\\'+str(D.resolve()) if os.name=='nt' else str(D.resolve())
with tempfile.TemporaryDirectory(dir=scratch) as temp:
    root=Path(temp); assert root.parent==Path(scratch)
    v=root/'venv';site=v/'Lib/site-packages';package=site/'core';package.mkdir(parents=True)
    source=package/'__init__.py';body=b'x=1\n';source.write_bytes(body)
    cache=package/'__pycache__'/('__init__.'+sys.implementation.cache_tag+'.pyc');cache.parent.mkdir()
    cache.write_bytes(data(source,body))
    with patch.object(m,'V',v),patch.object(m,'SITE',site):
        verified={source:hashlib.sha256(body).hexdigest()}
        prior=m.authenticate_pyc(cache,v,verified)
        key=cache.relative_to(v).as_posix()
        with patch.object(m,'authenticate_pyc',side_effect=AssertionError('unchanged cache recompiled')):
            result,matched,refreshed=driver.revalidate_cached_proofs(m,{key:prior},verified,{cache:('','')})
        assert matched==1 and not refreshed and result[key]==prior
        passed('tail_same_current_pyc_sha_reuses_compile_proof')
        cache.write_bytes(data(source,body,flags=1))
        original=m.authenticate_pyc
        with patch.object(m,'authenticate_pyc',wraps=original) as calls:
            result,matched,refreshed=driver.revalidate_cached_proofs(m,{key:prior},verified,{cache:('','')})
            assert calls.call_count==1
        assert matched==0 and refreshed==[key] and result[key]['sha256']==hashlib.sha256(cache.read_bytes()).hexdigest()
        passed('tail_changed_valid_pyc_authenticates_only_changed_file')
        cache.write_bytes(data(source,body,code=b'x=2\n'))
        try:
            driver.revalidate_cached_proofs(m,{key:prior},verified,{cache:('','')})
        except RuntimeError as error:
            assert 'compiled body differs' in str(error)
        else:
            raise AssertionError('tail reused changed malicious pyc')
        passed('tail_changed_forged_pyc_refused')
result={'status':'PASS_PUBLIC_INERT_ONLY','driver_sha256':hashlib.sha256(raw).hexdigest(),'checks':checks,'count':len(checks),'actual_capture':False,'actual_package_imports':False}
(D/'INERT_TAIL_CACHE_RESULT_v2.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'driver_sha256':result['driver_sha256'],'count':len(checks)}))
