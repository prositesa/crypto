import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from pydantic_core import core_schema

W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
Q=Path(__file__).parent
sys.path[:0]=[str(W),str(W/"src")]
p=W/"tests/unit/paper/test_financial_schema_adapters.py"
spec=importlib.util.spec_from_file_location("e11_schema_hook",p);assert spec and spec.loader
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
f=m.financial;policy=m._policy();assert f._codec_data(policy)==m._before_data(policy)
kind=f.PaperPoolGenesis;name="__get_pydantic_core_schema__";missing=object();old=vars(kind).get(name,missing)
def changed_hook(cls,source,handler):return core_schema.int_schema()
def outcome(operation):
    try:value=operation()
    except Exception as error:return {"kind":"REFUSAL","type":type(error).__name__,"text":str(error)}
    return {"kind":"BYTES","sha256":hashlib.sha256(value).hexdigest()}
identities=tuple(id(vars(kind)[name]) for name in ("__pydantic_core_schema__","__pydantic_validator__","__pydantic_serializer__"))
try:
    setattr(kind,name,classmethod(changed_hook))
    original=outcome(lambda:m._before_data(policy));candidate=outcome(lambda:f._codec_data(policy))
    assert tuple(id(vars(kind)[name]) for name in ("__pydantic_core_schema__","__pydantic_validator__","__pydantic_serializer__"))==identities
finally:
    if old is missing:delattr(kind,name)
    else:setattr(kind,name,old)
report={"grade":"HOST_PURE_DOMAIN_CAUSAL_ONLY_NOT_NATIVE","source":"0af00e2967e5cbb37a7473674024caac722b8a34","actual_same_schema_validator_serializer_identities":True,"mutation":"dependent PaperPoolGenesis custom core schema hook added, original compiled three refs unchanged, same publicDATA wallet10000","original_fresh_codec":original,"candidate_reused_codec":candidate,"matched":original==candidate}
(Q/"HOST_CHANGED_HOOK_CAUSE.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print(json.dumps(report,indent=2))
