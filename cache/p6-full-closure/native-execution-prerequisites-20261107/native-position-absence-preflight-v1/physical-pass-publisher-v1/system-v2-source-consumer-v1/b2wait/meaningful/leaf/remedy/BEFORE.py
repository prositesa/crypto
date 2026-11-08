from __future__ import annotations
import hashlib,importlib.util,json,sys,traceback
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime")
sys.path.insert(0,str(W/"src"))
path=W/"tests/unit/domain/test_native_recon_schema_adapter.py"
spec=importlib.util.spec_from_file_location("_pure_recon_schema_before",path)
assert spec is not None and spec.loader is not None
module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
assert Path(module.publication.__file__).resolve()==(W/"src/trader_domain/exec_publication.py").resolve()
assert not any(n.startswith("trader.") for n in sys.modules)
status="UNRUN"
try:
    module.test_fixed_recon_codec_does_not_rebuild_schema_for_same_declaration()
except AssertionError:
    status="EXPECTED_BEFORE_RED"
    traceback.print_exc()
else:
    status="UNEXPECTED_PASS"
result={"grade":"PURE_L0_HOST_BEFORE_CONTROL_NOT_NATIVE_RUNTIME", "status":status,"source_file_sha256":hashlib.sha256((W/"src/trader_domain/exec_publication.py").read_bytes()).hexdigest(),"test_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"runtime_imports":False,"limits":"Actualoriginalcodec andclosedDATA test only; no Source/Store/Root/approval/financialowner/native orphase claim."}
Q=Path(__file__).parent
(Q/"BEFORE_RESULT.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result,indent=2))
raise SystemExit(1 if status=="EXPECTED_BEFORE_RED" else 2)
