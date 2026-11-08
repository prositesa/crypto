from __future__ import annotations
import dataclasses, hashlib, inspect, json, sys, types, typing
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime")
sys.path.insert(0,str(W/"src"))
import pydantic
from pydantic import BaseModel,TypeAdapter
from trader_domain import exec_publication as pub
assert Path(pub.__file__).resolve()==(W/"src/trader_domain/exec_publication.py").resolve()
assert pydantic.__version__=="2.13.5"
assert not any(name.startswith("trader.") for name in sys.modules)
source=(W/"src/trader_domain/exec_publication.py").read_bytes()
assert source==__import__("subprocess").check_output(["git","show","1aff5eb8e:src/trader_domain/exec_publication.py"],cwd=W)
# Compile only the fixed original declaration; no model values or owners are made.
adapter=TypeAdapter(pub.ReconPublicationData)
queue=[pub.ReconPublicationData]; seen=set(); classes={}; annotations=[]
while queue:
    target=queue.pop()
    if id(target) in seen:continue
    seen.add(id(target))
    origin=typing.get_origin(target)
    args=typing.get_args(target)
    if origin is not None:
        queue.extend(args)
        if isinstance(origin,type): queue.append(origin)
        continue
    if not isinstance(target,type):
        continue
    if target.__module__ in {"builtins","typing","types","decimal","fractions","datetime"}:
        continue
    name=target.__module__+"."+target.__qualname__
    row={"name":name,"mro":[cls.__module__+"."+cls.__qualname__ for cls in target.__mro__],"kind":"enum/opaque","fields":[],"hooks":[]}
    if issubclass(target,BaseModel):
        row["kind"]="BaseModel"
        fields=target.model_fields
        for key,value in fields.items():
            row["fields"].append(key)
            queue.append(value.annotation)
            queue.extend(value.metadata)
    elif dataclasses.is_dataclass(target):
        row["kind"]="dataclass"
        hints=typing.get_type_hints(target,include_extras=True)
        for field in dataclasses.fields(target):
            row["fields"].append(field.name)
            queue.append(hints[field.name])
    for cls in target.__mro__:
        ns=vars(cls)
        for hook in ("__get_pydantic_core_schema__","__get_pydantic_json_schema__","__post_init__"):
            if hook in ns:
                value=ns[hook]
                fn=value.__func__ if isinstance(value,(classmethod,staticmethod)) else value
                row["hooks"].append({"owner":cls.__module__+"."+cls.__qualname__,"name":hook,"descriptor":type(value).__name__,"function":type(fn) is types.FunctionType})
    classes[name]=row
result={"grade":"EXPLICIT_HOST_METADATA_ONLY_FIXED_L0_SCHEMA_NO_VALUES_OR_RUNTIME","source_sha256":hashlib.sha256(source).hexdigest(),"actual_source_origin":str(Path(pub.__file__).resolve()),"pydantic":pydantic.__version__,"fixed_target":"trader_domain.exec_publication.ReconPublicationData","schema_compile_only":True,"class_count":len(classes),"classes":[classes[key] for key in sorted(classes)],"runtime_modules_imported":False,"limits":"Metadata census only; no financial/OrderRecord/ReadSet values or owners, no source/runtime/test execution/native or speed claim. No PAPERcodec or DTO reused."}
Q=Path(__file__).parent
(Q/"CENSUS.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print("COUNT",len(classes),"CENSUS",hashlib.sha256((Q/"CENSUS.json").read_bytes()).hexdigest())
for name,row in sorted(classes.items()):print(name,row["kind"],len(row["fields"]))
