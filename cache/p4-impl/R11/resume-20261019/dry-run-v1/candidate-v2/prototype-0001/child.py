import importlib.util,sys
from pathlib import Path
root,here,out=map(Path,sys.argv[1:])
sys.path[:0]=[str(root/'src'),str(root)]
import trader.risk
spec=importlib.util.spec_from_file_location('trader.risk.engine',here/'engine.py')
assert spec is not None and spec.loader is not None
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
setattr(trader.risk,'engine',module)
spec.loader.exec_module(module)
import pytest
raise SystemExit(pytest.main(['-q','--tb=short','-o','cache_dir='+str(out/'pytest-cache'),'--basetemp='+str(out/'tmp'),str(here/'test_engine_app.py')]))
