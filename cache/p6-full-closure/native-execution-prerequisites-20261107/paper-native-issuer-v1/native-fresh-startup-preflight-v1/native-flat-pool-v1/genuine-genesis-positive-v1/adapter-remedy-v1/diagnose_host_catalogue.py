import sys,importlib.util,traceback,json,hashlib
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
sys.path[:0]=[str(W),str(W/"src")]
import pytest
p=W/"tests/unit/paper/test_financial_schema_adapters.py"
spec=importlib.util.spec_from_file_location("e11_schema_after_control",p);assert spec and spec.loader
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
actual=Path(m.financial.__file__).resolve();assert actual==(W/"src/trader_domain/paper_financial.py").resolve()
results=[]
for native in (True,False):
 m.test_original_declared_proxy_policy_bytes_remain_exact(native);results.append({"case":"originalbyteparity","nativeflat":native,"result":"PASS"})
try:
 with pytest.MonkeyPatch.context() as patch:m.test_proxy_policy_builds_only_required_final_root_adapter(patch)
 results.append({"case":"constructorcount","result":"PASS"})
except Exception as error:
 traceback.print_exc();results.append({"case":"constructorcount","result":"FAIL","error":type(error).__name__})
 for frame,line in traceback.walk_tb(error.__traceback__):
  if frame.f_code is m.test_proxy_policy_builds_only_required_final_root_adapter.__code__:
   print("actual_constructor_count",len(frame.f_locals.get("annotations",[])));print("annotations",[repr(x) for x in frame.f_locals.get("annotations",[])])
for ann,adapter,deps in m.financial._CODEC_SCHEMA_TEMPLATES:
 bad=[c for c in deps if m.financial._codec_class_definition(c) is None]
 if bad:print("unqualified",repr(ann),[(c.__module__,c.__qualname__) for c in bad])
print("catalogue",len(m.financial._CODEC_SCHEMA_TEMPLATES),len(m.financial._CODEC_SCHEMA_ADAPTERS))
print(json.dumps(results));raise SystemExit(1 if any(x["result"]=="FAIL" for x in results) else 0)
