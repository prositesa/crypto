import ast
import json
import subprocess
import sys
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/continuation-20261024'
archive=cache/'linux-archives/P4-GUARD-REGRESSION-RED'
original=root/'.cache/si-impl/SI1/candidate/tree/tests/safebox/test_guard_rules.py'
test='tests/safebox/test_guard_rules.py'
old={n.name for n in ast.parse(original.read_text(encoding='utf-8')).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
nodes=[n.name for n in ast.parse((archive/'source'/test).read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name not in old]
assert len(nodes)>7 and all(n.startswith('test_') for n in nodes)
print(json.dumps({'selected_new_functions':nodes,'original_kernel':'UNCHANGED','expected_new_regressions':32,'fee_cap_positive_control':1}),flush=True)
raise SystemExit(subprocess.call([sys.executable,'-I',str(cache/'run_pinned_linux.py'),str(archive),'P4-GUARD-ORIGINAL-REGRESSION',*[test+'::'+n for n in nodes]],cwd=root))
