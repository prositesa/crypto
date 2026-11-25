"""One ordinary Linux own-files core+namespace mechanics run, never Root acceptance."""
from __future__ import annotations
import importlib.util,json,os,sys,unittest
from pathlib import Path
A=Path(__file__).resolve().parent
suite=unittest.TestSuite()
for name in ("core_selfcheck","namespace_selfcheck"):
 spec=importlib.util.spec_from_file_location("p6_disposition_"+name,A/(name+".py"));assert spec and spec.loader
 module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
 suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
result=unittest.TextTestRunner(verbosity=2).run(suite)
print(json.dumps({"scope":"ACTUAL_OWN_UID_FILESYSTEM_MECHANICS_NOT_NATIVE_AUTHORITY","actual_uid":os.geteuid(),"tests":result.testsRun,"failed":len(result.failures),"errors":len(result.errors),"product_imports_or_Root_profile_or_SSH":False}))
raise SystemExit(0 if result.wasSuccessful() else 1)
