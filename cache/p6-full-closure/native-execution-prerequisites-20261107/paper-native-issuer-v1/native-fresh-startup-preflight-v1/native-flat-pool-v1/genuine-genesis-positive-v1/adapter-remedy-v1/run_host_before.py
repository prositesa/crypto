import sys,importlib.util,traceback,json,hashlib
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
sys.path[:0]=[str(W),str(W/"src")]
import pytest
p=W/"tests/unit/paper/test_financial_schema_adapters.py"
spec=importlib.util.spec_from_file_location("e11_schema_before_control",p);assert spec and spec.loader
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
actual=Path(m.financial.__file__).resolve();assert actual==(W/"src/trader_domain/paper_financial.py").resolve()
assert hashlib.sha256(actual.read_bytes()).hexdigest()=="c48006bc6d33fe42a66f66b5fad3722091ca0ceab777e584578e986bd3c333e4"
m.test_original_declared_proxy_policy_bytes_remain_exact(True)
m.test_original_declared_proxy_policy_bytes_remain_exact(False)
count=None;expected_red=False
try:
 with pytest.MonkeyPatch.context() as patch:m.test_proxy_policy_builds_only_required_final_root_adapter(patch)
except AssertionError as error:
 expected_red=True
 for frame,line in traceback.walk_tb(error.__traceback__):
  if frame.f_code is m.test_proxy_policy_builds_only_required_final_root_adapter.__code__:
   count=len(frame.f_locals["annotations"])
 print("EXPECTED HOST BEFORE RED:");traceback.print_exc()
assert expected_red and count and count>1
result={"grade":"HOST_PURE_DOMAIN_EXPECTED_BEFORE_RED_NOT_NATIVE","source_sha256":hashlib.sha256(actual.read_bytes()).hexdigest(),"test_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"actual_original_adapter_constructions":count,"expected_after_count":1,"original_byte_parity_cases_passed":2,"policy_values":"public synthetic originalvalidated nativeflat+legacy DATA only","runtime_financial_owners_constructed":0,"product_source_unchanged":True,"test_import":"explicit real file loader; no fake package/platform or fcntl shim; bypasses unrelatedLinux-only paper package initialisation for HOST control only"}
out=Path(__file__).with_name("HOST_BEFORE_RESULT.json");assert not out.exists();out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps(result))
