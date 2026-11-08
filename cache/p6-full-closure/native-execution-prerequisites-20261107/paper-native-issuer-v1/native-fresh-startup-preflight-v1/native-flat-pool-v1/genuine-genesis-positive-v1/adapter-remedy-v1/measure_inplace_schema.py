import hashlib
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
Q=Path(__file__).parent
sys.path[:0]=[str(W),str(W/"src")]
p=W/"tests/unit/paper/test_financial_schema_adapters.py"
spec=importlib.util.spec_from_file_location("e11_schema_inplace",p)
assert spec and spec.loader
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
f=m.financial;policy=m._policy()
assert f._codec_data(policy)==m._before_data(policy)
schema=f.PaperPoolGenesis.__pydantic_core_schema__
def descendants(item):
    if isinstance(item,dict):
        yield item
        for value in item.values():yield from descendants(value)
    elif isinstance(item,(list,tuple)):
        for value in item:yield from descendants(value)
models=[item for item in descendants(schema) if item.get("type")=="model-fields" and "wallet" in item.get("fields",{})]
assert len(models)==1
wallet=models[0]["fields"]["wallet"]["schema"]
decimals=[item for item in descendants(wallet) if item.get("type")=="decimal"]
assert len(decimals)==1
target=decimals[0];missing=object();old=target.get("gt",missing)
identities=tuple(id(vars(f.PaperPoolGenesis)[name]) for name in ("__pydantic_core_schema__","__pydantic_validator__","__pydantic_serializer__"))
def outcome(operation):
    try:value=operation()
    except Exception as error:return {"kind":"REFUSAL","type":type(error).__name__,"text":str(error)}
    return {"kind":"BYTES","sha256":hashlib.sha256(value).hexdigest()}
try:
    target["gt"]=Decimal(10001)
    original=outcome(lambda:m._before_data(policy))
    candidate=outcome(lambda:f._codec_data(policy))
    assert tuple(id(vars(f.PaperPoolGenesis)[name]) for name in ("__pydantic_core_schema__","__pydantic_validator__","__pydantic_serializer__"))==identities
finally:
    if old is missing:del target["gt"]
    else:target["gt"]=old
report={"grade":"HOST_PURE_DOMAIN_CAUSAL_ONLY_NOT_NATIVE","source":"0af00e2967e5cbb37a7473674024caac722b8a34","actual_same_schema_validator_serializer_identities":True,"mutation":"existing PaperPoolGenesis core_schema wallet Decimal gt10001 in-place; declared publicDATA wallet10000 unchanged","original_fresh_codec":original,"candidate_reused_codec":candidate,"matched":original==candidate}
(Q/"HOST_INPLACE_SCHEMA_CAUSE.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print(json.dumps(report,indent=2))
