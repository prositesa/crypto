import sys,json,dataclasses,hashlib
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
sys.path.insert(0,str(W/"src"))
from pydantic import TypeAdapter,BaseModel
from trader_domain import paper_financial as f
roots=(f.PaperFinancialPolicy,f.PaperFinancialInputs,f.PaperFinancialCut)
annotations=[]
for root in roots:
 annotations.append(root)
 for field in root.model_fields.values():
  a=field.rebuild_annotation();annotations.append(a)
  if isinstance(a,type) and dataclasses.is_dataclass(a):
   annotations.extend(x.type for x in dataclasses.fields(a))
deps=set()
def walk(v,seen):
 if isinstance(v,(dict,list,tuple)):
  if id(v) in seen:return
  seen.add(id(v))
  if isinstance(v,dict):
   c=v.get("cls")
   if isinstance(c,type):deps.add(c)
   for z in v.values():walk(z,seen)
  else:
   for z in v:walk(z,seen)
for a in annotations:walk(TypeAdapter(a).core_schema,set())
rows=[]
for c in sorted(deps,key=lambda c:(c.__module__,c.__qualname__)):
 rows.append({"class":c.__module__+"."+c.__qualname__,"pydantic_model":issubclass(c,BaseModel),"dataclass":dataclasses.is_dataclass(c),"has_original_schema_validator_serializer":all(hasattr(c,n) for n in ("__pydantic_core_schema__","__pydantic_validator__","__pydantic_serializer__")),"dataclass_fields":len(dataclasses.fields(c)) if dataclasses.is_dataclass(c) else None})
cls=f.PaperFinancialPolicy;ann=cls;old=TypeAdapter(cls);oldv=cls.__pydantic_validator__;olds=cls.__pydantic_serializer__
cls.model_rebuild(force=True)
new=TypeAdapter(cls)
rebuild={"same_annotation_identity":ann is cls,"old_adapter_validator_is_current":old.validator is cls.__pydantic_validator__,"new_adapter_validator_is_current":new.validator is cls.__pydantic_validator__,"validator_replaced":oldv is not cls.__pydantic_validator__,"serializer_replaced":olds is not cls.__pydantic_serializer__}
assert rebuild["same_annotation_identity"] and not rebuild["old_adapter_validator_is_current"] and rebuild["new_adapter_validator_is_current"]
result={"grade":"HOST_METADATA_ONLY_NO_VALUES_OR_NATIVE_PERFORMANCE","financial_values_or_runtime_owners_created":0,"fixed_annotation_targets":len(annotations),"transitive_schema_classes":rows,"actual_same_class_model_rebuild_witness":rebuild,"conclusion":"Annotation identity alone is insufficient for reused adapters. Compare fixed original schema/validator/serializer declaration references and fall back to original fresh construction after rebuild; never cache values or grant authority."}
out=Path(__file__).with_name("HOST_SCHEMA_DEPENDENCIES.json");assert not out.exists();out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps({"classes":len(rows),"models":sum(r["pydantic_model"] for r in rows),"dataclasses":sum(r["dataclass"] for r in rows),"model_rebuild":rebuild,"sha256":hashlib.sha256(out.read_bytes()).hexdigest()}))
