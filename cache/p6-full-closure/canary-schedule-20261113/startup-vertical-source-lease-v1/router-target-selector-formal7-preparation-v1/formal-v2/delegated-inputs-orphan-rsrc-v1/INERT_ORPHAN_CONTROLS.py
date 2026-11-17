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

D=Path(__file__).parent
raw=(D/'PROPOSED_DELEGATED_INPUTS.py').read_bytes()
spec=importlib.util.spec_from_file_location('public_orphan',D/'PROPOSED_DELEGATED_INPUTS.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
checks=[]


def passed(name):checks.append({'control':name,'pass':True})


def refuse(name,fn):
    try:fn()
    except (RuntimeError,FileNotFoundError):passed(name)
    else:raise AssertionError('accepted '+name)


scratch='\\\\?\\'+str(D.resolve()) if os.name=='nt' else str(D.resolve())
with tempfile.TemporaryDirectory(dir=scratch) as temp:
    root=Path(temp);assert root.parent==Path(scratch)
    cached=root/'__pycache__';cached.mkdir()
    orphan=cached/('a.'+sys.implementation.cache_tag+'.pyc');orphan.write_bytes(b'NEVER READ OR EXECUTE')
    original_open=Path.open
    def no_payload(path,*a,**k):
        assert path!=orphan,'orphan payload was opened'
        return original_open(path,*a,**k)
    with patch.object(Path,'open',no_payload):
        proof=m.qualify_editable_pyc(orphan,root,{},m.CPYTHON_SOURCE_LOADER_SHA256)
    assert proof['status']=='ORPHAN_TAGGED_INACTIVE' and proof['bytecode_payload_read'] is False
    assert proof['source_candidates_absent']==['a.py','a.pyw']
    passed('both_source_suffixes_absent_orphan_body_never_opened')
    alt=root/'a.pyw';alt.write_bytes(b'raise RuntimeError("not executed")\n')
    refuse('present_pyw_cannot_be_waived',lambda:m.qualify_editable_pyc(orphan,root,{},m.CPYTHON_SOURCE_LOADER_SHA256));alt.unlink()
    py=root/'a.py';py.write_bytes(b'x=1\n')
    refuse('present_unqualified_py_cannot_be_waived',lambda:m.qualify_editable_pyc(orphan,root,{},m.CPYTHON_SOURCE_LOADER_SHA256));py.unlink()
    legacy=root/'a.pyc';legacy.write_bytes(b'legacy should remain strict')
    refuse('legacy_orphan_has_no_tagged_cache_exception',lambda:m.qualify_editable_pyc(legacy,root,{},m.CPYTHON_SOURCE_LOADER_SHA256))
    foreign=cached/'a.cpython-999.pyc';foreign.write_bytes(b'foreign must not be waived')
    refuse('foreign_tag_not_waived',lambda:m.qualify_editable_pyc(foreign,root,{},m.CPYTHON_SOURCE_LOADER_SHA256))
    with patch.object(m.importlib.machinery,'SOURCE_SUFFIXES',['.py','.pyw','.alt']):
        refuse('unexpected_source_suffix_refused',lambda:m.qualify_editable_pyc(orphan,root,{},m.CPYTHON_SOURCE_LOADER_SHA256))
    z=root/'z.py';body=b'x=1\n';z.write_bytes(body)
    zcache=cached/('z.'+sys.implementation.cache_tag+'.pyc')
    zcache.write_bytes(importlib.util.MAGIC_NUMBER+struct.pack('<I',3)+importlib.util.source_hash(body)+marshal.dumps(compile(b'x=2\n',str(z),'exec')))
    with patch.object(m,'P',root):
        checkpoint=root/'cache.progress.jsonl'
        refuse('later_bad_cache_still_fails',lambda:m.qualify_editable_caches({orphan,zcache},root,{z:hashlib.sha256(body).hexdigest()},m.CPYTHON_SOURCE_LOADER_SHA256,checkpoint))
        frames=[json.loads(row) for row in checkpoint.read_bytes().splitlines()]
        assert [x['kind'] for x in frames]==['BEGIN','EDITABLE_CACHE_COMPLETE','ERROR']
        assert frames[1]['data']['proof']['status']=='ORPHAN_TAGGED_INACTIVE' and frames[-1]['data']['path']==zcache.relative_to(root).as_posix()
        passed('incremental_checkpoint_preserves_prior_classification_and_exact_failure')
        old=checkpoint.read_bytes()
        zcache.write_bytes(importlib.util.MAGIC_NUMBER+struct.pack('<I',3)+importlib.util.source_hash(body)+marshal.dumps(compile(body,str(z),'exec')))
        result=m.qualify_editable_caches({orphan,zcache},root,{z:hashlib.sha256(body).hexdigest()},m.CPYTHON_SOURCE_LOADER_SHA256,root/'new.progress.jsonl')
        assert len(result)==2 and checkpoint.read_bytes()==old
        passed('successful_cache_batch_preserves_old_failed_checkpoint')
assert '.pyw' in m.IMPORT_SUFFIXES
passed('existing_raw_census_includes_pyw')
assert (D/'PROPOSED_DELEGATED_INPUTS.py').read_bytes()==raw
result={'status':'PASS_PUBLIC_INERT_ONLY','helper_sha256':hashlib.sha256(raw).hexdigest(),'checks':checks,'count':len(checks),'actual_capture':False,'actual_package_import':False,'payload_execution':False}
(D/'INERT_ORPHAN_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'count':len(checks),'helper_sha256':result['helper_sha256']}))
