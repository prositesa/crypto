from pathlib import Path
import ast
import hashlib
import re
import subprocess
import json
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/async1cb-failed1'
HEAD='1cbb935dbaf35efd65158e2e86429b911fffc3cf'
SELECTORS=('tests/unit/execution/test_async_native_publication.py::test_tx1_and_tx2_are_awaited_on_final_record_before_one_real_handoff',)
assert not Q.exists()
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==HEAD
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
Q.mkdir()
(Q/'SELECTORS.txt').write_text('\n'.join(SELECTORS)+'\n',encoding='utf-8')
runner=(R/'.cache/async91d-first/runner.py').read_text(encoding='utf-8')
runner,n=re.subn(r'^    assert tuple\(selectors\) == .*$',lambda m:'    assert tuple(selectors) == '+repr(SELECTORS),runner,count=1,flags=re.M);assert n==1
assert runner.count("outcomes['passed']==36")==1
runner=runner.replace("outcomes['passed']==36","outcomes['passed']==1")
ast.parse(runner);(Q/'runner.py').write_text(runner,encoding='utf-8',newline='\n')
pin=hashlib.sha256((Q/'runner.py').read_bytes()).hexdigest()
caller=(R/'.cache/async91d-first/caller.py').read_text(encoding='utf-8')
for name,value in {'RUNNER_SHA':repr(pin),'HEAD':repr(HEAD),'LABEL':repr('P5-ASYNC-1CB-FAILED1-CLONE-X86'),'SELECTORS':repr(SELECTORS),'EXPECTED_SELECTORS':repr(SELECTORS)}.items():
    caller,n=re.subn('^'+name+r'=.*$',lambda m,name=name,value=value:name+'='+value,caller,count=1,flags=re.M);assert n==1
caller=caller.replace("'literal_test_cases':36","'literal_test_cases':1").replace("report['outcomes']['passed']==36","report['outcomes']['passed']==1")
ast.parse(caller);(Q/'caller.py').write_text(caller,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(Q/'runner.py'),'freeze',str(W),str(Q/'frozen-source')],cwd=R,check=True)
print(json.dumps({'head':HEAD,'only_failed1':SELECTORS,'status':'PREPARED_NOT_NATIVE_STARTED','caller':str(Q/'caller.py')}))
