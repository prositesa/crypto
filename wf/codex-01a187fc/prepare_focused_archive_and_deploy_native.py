"""Join scope receipts as produced, and prepare only new deploy controls for first native use."""
from pathlib import Path
import ast
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
old=(R/'_wf/codex-01a187fc/archive_current_bounded_x86.py').read_text(encoding='utf-8')
token="assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'"
assert old.count(token)==1
new=old.replace(token,"assert isinstance(receipt['scope'], dict)\nassert receipt['scope']['required'] == start['command'][start['command'].index('--') + 1:]\nassert receipt['scope']['delta'] is False",1)
token="'scope': 'DIAGNOSTIC_NOT_QUALIFYING'"
assert new.count(token)==1
new=new.replace(token,"'scope': receipt['scope']",1)
ast.parse(new)
p=R/'_wf/codex-01a187fc/archive_current_focused_x86.py'
assert not p.exists()
p.write_text(new,encoding='utf-8')
T=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1'
base='06add968e5ae974cafa82b1bfdfe6585fe7a7469'
head='6e9e65ac96637ad189193f027e26d4ebacaa9c4c'
name='tests/unit/scaffold/test_sync_state.py'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def source(revision):
    return subprocess.check_output(['git','-c','core.fsmonitor=false','show',revision+':'+name],cwd=R,env=env).decode('utf-8')
oldtree=ast.parse(source(base))
current=ast.parse(source(head))
oldnames={n.name for n in oldtree.body if isinstance(n,ast.FunctionDef)}
nodes=[n for n in current.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_') and n.name not in oldnames]
assert nodes
selectors=[name+'::'+n.name for n in nodes]
p=T/'NATIVE_NEW.json'
assert not p.exists()
p.write_text(json.dumps(selectors,indent=2)+'\n',encoding='utf-8')
p=T/'ROOT_NATIVE_NEW_DECLARATION.json'
assert not p.exists()
p.write_text(json.dumps({'head':head,'base':base,'selectors':selectors,'expected_cases':30,'case_count_status':'DECLARED_FROM_AUTHOR_PACKET_NOT_RUNTIME_MEASURED_YET','scope':'FIRST_NEW_MANIFEST_OPTION_CONTROLS_ONLY_NATIVE; legacy actual1894local held; no wholephase acceptance'},indent=2)+'\n',encoding='utf-8')
print('FORMAL_ARCHIVER_PREPARED; NEW_NATIVE_SELECTORS',len(selectors),json.dumps(selectors))
