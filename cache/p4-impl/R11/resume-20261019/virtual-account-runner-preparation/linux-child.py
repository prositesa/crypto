import hashlib, importlib, json, os, platform, sys
from pathlib import Path
folder = Path(sys.argv[1])
inputs = json.loads((folder / 'inputs.json').read_bytes())
expected, production, auxiliary = inputs['expected'], inputs['production'], inputs['auxiliary']
tests, test_modules = inputs['tests'], set(inputs['test_modules'])
expected_deselection = inputs['expected_deselection']
assert test_modules == {node.split('::')[0] for node in tests}
is_linux = sys.platform == 'linux'
root = Path('/repo') if is_linux else Path.cwd()
assert platform.python_version() == ('3.14.8' if is_linux else '3.14.6')
assert sys.platform == ('linux' if is_linux else 'win32')
assert sys.dont_write_bytecode and not Path(sys.pycache_prefix).exists()
assert sys.pycache_prefix == ('/tmp/virtual-account-pycache' if is_linux else str(folder / 'fresh-cache'))
if is_linux:
    assert (os.getuid(), os.getgid()) == (1000, 1000)
    assert Path(sys.executable).resolve() == Path('/opt/venv/bin/python').resolve()
    assert Path('/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth').read_bytes() == b'/repo/src\n'
sys.path[:0] = [str(root / 'src'), str(root)]
proof = {'python':sys.version,'platform':sys.platform,'executable':sys.executable,
         'pycache_prefix':sys.pycache_prefix,'production':{},'auxiliary':{},
         'collected':[],'deselected':[],'test_modules':{}}
if is_linux:
    proof.update(uid=os.getuid(),gid=os.getgid())
for name, relative in production.items():
    module = importlib.import_module(name)
    origin = Path(module.__file__).resolve()
    assert origin == root / relative
    digest = hashlib.sha256(origin.read_bytes()).hexdigest()
    assert digest == expected[relative]
    proof['production'][name] = {'path':str(origin),'sha256':digest}
def write_new(name, value):
    with (folder / name).open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,indent=2)
        stream.write('\n')
import pytest
class Proof:
    def pytest_deselected(self, items):
        proof['deselected'].extend(item.nodeid for item in items)
    def pytest_collection_finish(self, session):
        from hypothesis import settings
        active = settings()
        assert active.max_examples == 500 and active.derandomize and active.database is None and active.deadline is None
        proof['hypothesis'] = {'max_examples':active.max_examples,'derandomize':active.derandomize,'database_none':active.database is None,'deadline_none':active.deadline is None}
        for item in session.items:
            origin = Path(item.module.__file__).resolve()
            relative = origin.relative_to(root).as_posix()
            assert relative in test_modules
            digest = hashlib.sha256(origin.read_bytes()).hexdigest()
            assert digest == expected[relative]
            proof['test_modules'][relative] = {'path':str(origin),'sha256':digest}
            proof['collected'].append(item.nodeid)
        for name, relative in auxiliary.items():
            module = sys.modules.get(name)
            assert module is not None, name
            origin = Path(module.__file__).resolve()
            assert origin == root / relative
            digest = hashlib.sha256(origin.read_bytes()).hexdigest()
            assert digest == expected[relative]
            proof['auxiliary'][name] = {'path':str(origin),'sha256':digest}
        assert set(proof['test_modules']) == test_modules and proof['collected']
        assert proof['deselected'] == expected_deselection
        write_new('collection.json', proof)
code = None
try:
    code = pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(folder/'tmp'),
                       '--junitxml='+str(folder/'tests.xml'),'-o','faulthandler_timeout=60',
                       *('--deselect='+node for node in expected_deselection),*tests],plugins=[Proof()])
finally:
    proof['pytest_exit'] = None if code is None else int(code)
    proof['source_hashes_after'] = {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in expected}
    write_new('imports.json' if is_linux else 'identity.json', proof)
assert proof['source_hashes_after'] == expected
raise SystemExit(code)
