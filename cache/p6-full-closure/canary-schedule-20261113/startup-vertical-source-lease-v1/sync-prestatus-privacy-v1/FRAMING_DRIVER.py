import sys,json,pathlib
root=pathlib.Path(sys.argv[1]).resolve();sys.path.insert(0,str(root))
from scripts import sync_state
assert pathlib.Path(sync_state.__file__).resolve()==root/'scripts'/'sync_state.py'
import pytest
code=pytest.main(['tests/unit/scaffold/test_sync_state.py','-k','tree_index_reject_empty or empty_tree_or_index','-q','--tb=short','--basetemp',sys.argv[2],'--junitxml',sys.argv[3]])
origins={name:getattr(mod,'__file__',None) for name,mod in sys.modules.items() if name=='scripts.sync_state' or name=='tests.unit.scaffold.test_sync_state' or name=='tests.conftest' or name.startswith('trader')}
pathlib.Path(sys.argv[4]).write_text(json.dumps({'pytest_exit':code,'origins':origins},indent=2),encoding='utf-8')
assert not any(name.startswith('trader') for name in origins)
for name,value in origins.items():
 assert value and pathlib.Path(value).resolve().is_relative_to(root),(name,value)
raise SystemExit(code)
