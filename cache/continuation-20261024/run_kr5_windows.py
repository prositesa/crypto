import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-kr5-book'
out=root/'.cache/continuation-20261024/kr5'
out.mkdir(exist_ok=True)
prefix=sys.argv[1]
paths=['src/trader_domain/ws_book.py',
       'tests/unit/domain/test_kraken_ws_book.py',
       'tests/unit/domain/test_kraken_ws_book_properties.py',
       'tests/unit/domain/test_kraken_ws_book_replay.py',
       'tests/unit/domain/data/ws_book/kraken_sol_sample.json',
       'tests/unit/domain/data/ws_book/README.md']
def pins():
    return {name:hashlib.sha256((tree/name).read_bytes()).hexdigest() for name in paths}
before=pins()
env=dict(os.environ)
env['PYTHONPATH']=str(tree/'src')+os.pathsep+str(tree)
code="import pathlib,sys; import trader_domain.ws_book as b; assert pathlib.Path(b.__file__).is_relative_to(pathlib.Path.cwd()), b.__file__; print('TEST_SOURCE', b.__file__,flush=True); import pytest; raise SystemExit(pytest.main(sys.argv[1:]))"
command=[str(root/'.venv/Scripts/python.exe'),'-B','-c',code,'-q','-p','no:cacheprovider',
         '--basetemp='+str(out/(prefix+'-temp')),'--junitxml='+str(out/(prefix+'.xml')),
         *sys.argv[2:]]
log=out/(prefix+'.txt')
assert not log.exists()
with log.open('w',encoding='utf-8') as handle:
    done=subprocess.run(command,cwd=tree,env=env,stdout=handle,stderr=subprocess.STDOUT)
after=pins()
record={'exit':done.returncode,'command':command,'before':before,'after':after,'unchanged':before==after}
(out/(prefix+'.json')).write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps({'exit':done.returncode,'unchanged':before==after}))
print(log.read_text(encoding='utf-8')[-10000:])
raise SystemExit(done.returncode)
