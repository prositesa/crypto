import importlib.util, sys
sys.path.insert(0, ".")
from tests.architecture.rules import scope as new
from tests.architecture.rules.sources import python_files, scan_files

spec = importlib.util.spec_from_file_location("scope_before", ".cache/eng-fix/scope.before.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)

files = python_files("src")
a = {f.render() for f in scan_files(old.scan_scope_law, files)}
b = {f.render() for f in scan_files(new.scan_scope_law, files)}
print("old", len(a), "new", len(b))
print("only old:", sorted(a - b))
print("only new:", sorted(b - a))
