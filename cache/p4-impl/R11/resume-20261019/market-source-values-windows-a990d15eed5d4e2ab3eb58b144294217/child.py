
import hashlib, importlib, json, platform, sys
from pathlib import Path
root=Path.cwd();folder=Path(sys.argv[1]);expected=json.loads(sys.argv[2]);production=json.loads(sys.argv[3]);tests=json.loads(sys.argv[4]);auxiliary=json.loads(sys.argv[5])
assert platform.python_version()=='3.14.6' and sys.platform=='win32'
assert sys.dont_write_bytecode and not Path(sys.pycache_prefix).exists()
assert Path(sys.pycache_prefix)==folder/'fresh-cache'
sys.path[:0]=[str(root/'src'),str(root)]
proof={'python':sys.version,'platform':sys.platform,'executable':sys.executable,
       'dont_write_bytecode':sys.dont_write_bytecode,'pycache_prefix':sys.pycache_prefix,
       'production':{},'auxiliary':{},
       'collected':[],'deselected':[],'test_modules':{}}
for name,relative in production.items():
    module=importlib.import_module(name);origin=Path(module.__file__).resolve()
    assert origin==root/relative
    digest=hashlib.sha256(origin.read_bytes()).hexdigest();assert digest==expected[relative]
    proof['production'][name]={'path':str(origin),'sha256':digest}
def write_new(name,value):
    with (folder/name).open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,indent=2);stream.write('\n')
import pytest
class Proof:
    def pytest_deselected(self,items):
        proof['deselected'].extend(item.nodeid for item in items)
    def pytest_collection_finish(self,session):
        from hypothesis import settings
        active=settings()
        assert active.max_examples==500 and active.derandomize and active.database is None and active.deadline is None
        proof['hypothesis']={'max_examples':active.max_examples,'derandomize':active.derandomize,
                            'database_none':active.database is None,'deadline_none':active.deadline is None}
        for item in session.items:
            path=Path(item.module.__file__).resolve();name=path.relative_to(root).as_posix()
            assert name in tests
            digest=hashlib.sha256(path.read_bytes()).hexdigest();assert digest==expected[name]
            proof['test_modules'][name]={'path':str(path),'sha256':digest}
            proof['collected'].append(item.nodeid)
        for module_name,relative in auxiliary.items():
            module=sys.modules.get(module_name)
            assert module is not None, module_name
            origin=Path(module.__file__).resolve()
            assert origin==root/relative
            digest=hashlib.sha256(origin.read_bytes()).hexdigest();assert digest==expected[relative]
            proof['auxiliary'][module_name]={'path':str(origin),'sha256':digest}
        assert set(proof['test_modules'])==set(tests)
        assert proof['collected']
        assert proof['deselected']==['tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection']
        write_new('collection.json',proof)
code=None
try:
    code=pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(folder/'tmp'),
                     '--junitxml='+str(folder/'tests.xml'),'-o','faulthandler_timeout=60',
                     '--deselect=tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection',*tests],plugins=[Proof()])
finally:
    proof['pytest_exit']=None if code is None else int(code)
    proof['source_hashes_after']={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in expected}
    write_new('identity.json',proof)
assert proof['source_hashes_after']==expected
raise SystemExit(code)
