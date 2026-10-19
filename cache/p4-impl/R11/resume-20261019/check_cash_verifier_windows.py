"""Bounded focused Windows clock proof; preserves raw failures and timeout pipes."""
import argparse
from datetime import datetime, UTC
import hashlib
import json
from pathlib import Path
import subprocess
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
FILES = ('src/trader_domain/risk_verify.py','src/trader_domain/risk_book.py','src/trader_domain/risk_evaluate.py','src/trader_domain/risk_inputs.py','tests/unit/risk/test_cash_verifier_cost.py')


def pins():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('nodes', nargs='*')
    args = parser.parse_args()
    selected = args.nodes or ['tests/unit/risk/test_cash_verifier_cost.py']
    folder = HERE / ('cash-v-windows-' + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    before = pins()
    (folder/'pins.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
    child = r'''
import hashlib, importlib, json, platform, sys
from pathlib import Path
assert platform.python_version()=='3.14.6' and sys.platform=='win32'
root=Path.cwd();folder=Path(sys.argv[1]);expected=json.loads(sys.argv[2]);nodes=json.loads(sys.argv[3])
assert not Path(sys.pycache_prefix).exists() and sys.dont_write_bytecode
sys.path[:0]=[str(root/'src'),str(root)]
proof={'python':sys.version,'executable':sys.executable,'pycache_prefix':sys.pycache_prefix,'sources':{}}
for name,path in [('trader_domain.risk_verify','src/trader_domain/risk_verify.py'),('trader_domain.risk_book','src/trader_domain/risk_book.py'),('trader_domain.risk_evaluate','src/trader_domain/risk_evaluate.py'),('trader_domain.risk_inputs','src/trader_domain/risk_inputs.py')]:
    module=importlib.import_module(name);actual=Path(module.__file__).resolve();assert actual==root/path
    digest=hashlib.sha256(actual.read_bytes()).hexdigest();assert digest==expected[path]
    proof['sources'][name]={'path':str(actual),'sha256':digest}
import pytest
class Proof:
    def pytest_deselected(self,items):
        proof['deselected']=[item.nodeid for item in items]
    def pytest_collection_finish(self,session):
        proof['collected']=[item.nodeid for item in session.items]
        proof['test_origins']={}
        for item in session.items:
            module=importlib.import_module(item.module.__name__)
            path=Path(module.__file__).resolve();name=path.relative_to(root).as_posix()
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            assert digest==expected[name]
            proof['test_origins'][name]={'path':str(path),'sha256':digest}
        (folder/'imports-collection.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(folder/'tmp'),
    '--junitxml='+str(folder/'tests.xml'),'-o','faulthandler_timeout=20',*nodes],plugins=[Proof()]))
'''
    command=[str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-X','pycache_prefix='+str(folder/'fresh-cache'),
             '-c',child,str(folder),json.dumps(before),json.dumps(selected)]
    receipt={'utc':datetime.now(UTC).isoformat(),'helper_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             'command':command,'before':before,'scope':'Focused independent V primitive tests and actual verifier delegation only; no phase acceptance'}
    done=None
    try:
        done=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',
                            errors='backslashreplace',timeout=90,check=False)
        (folder/'stdout.txt').write_text(done.stdout,encoding='utf-8')
        (folder/'stderr.txt').write_text(done.stderr,encoding='utf-8')
        receipt['exit']=done.returncode
    except Exception as error:
        receipt['error']={'type':type(error).__name__,'message':str(error)}
        if isinstance(error,subprocess.TimeoutExpired):
            for label,raw in [('stdout',error.stdout),('stderr',error.stderr)]:
                if isinstance(raw,bytes): raw=raw.decode('utf-8',errors='backslashreplace')
                (folder/(label+'.txt')).write_text(raw or '',encoding='utf-8')
    receipt['after']=pins();receipt['unchanged']=receipt['after']==before
    if (folder/'tests.xml').exists():
        tree=ET.parse(folder/'tests.xml')
        receipt['counts']={'tests':len(tree.findall('.//testcase')),
            **{k:len(tree.findall('.//'+v)) for k,v in [('failures','failure'),('errors','error'),('skipped','skipped')]}}
        collection=json.loads((folder/'imports-collection.json').read_text())
        receipt['collected_count_matches']=len(collection['collected'])==receipt['counts']['tests']
        receipt['deselected']=collection.get('deselected',[])
    receipt['passed']=bool(done and done.returncode==0 and receipt['unchanged'] and receipt.get('collected_count_matches'))
    (folder/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(json.dumps({'receipt':str(folder/'receipt.json'),'passed':receipt['passed'],'counts':receipt.get('counts'),'deselected':receipt.get('deselected')}))
    return 0 if receipt['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
